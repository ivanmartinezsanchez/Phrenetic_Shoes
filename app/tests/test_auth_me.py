from datetime import datetime, timezone

import jwt
import pytest
from sqlalchemy import func, select, update

from app.modelos import Cliente, Usuario
from app.utils.tokens import create_access_token


@pytest.fixture(autouse=True)
def configure_authentication(auth_runtime):
    return auth_runtime


@pytest.fixture
def account(db_session):
    user = Usuario(nombre='Mi cuenta', email='mi.cuenta@example.com',
                   password_hash='hash_ficticio_solo_para_lectura', rol='admin')
    db_session.add(user)
    db_session.commit()
    return user


def authorization(user_id, settings):
    return {'Authorization': 'Bearer ' + create_access_token(user_id, settings=settings)}


@pytest.mark.parametrize('role', ['admin', 'operador', 'cliente'])
def test_me_returns_only_public_fields_for_each_role(client, db_session, account, auth_runtime, role):
    account.rol = role
    if role == 'cliente':
        account.cliente = Cliente(nombre='Mi ficha', email='mi.cuenta@example.com')
    db_session.commit()
    response = client.get('/auth/me', headers=authorization(account.id, auth_runtime[0]))
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    data = response.json()
    assert data == {
        'id': account.id, 'nombre': account.nombre, 'email': account.email,
        'rol': role, 'activo': True, 'fecha_creacion': data['fecha_creacion'],
        'cliente_id': account.cliente_id, 'fecha_expiracion':None,
    }
    assert data['fecha_creacion']
    assert account.password_hash not in response.text and 'password_hash' not in response.text
    assert 'access_token' not in response.text


@pytest.mark.parametrize('header', [None, 'Basic abc', 'Bearer', 'Bearer texto_invalido', 'Token abc'])
def test_me_rejects_missing_or_malformed_bearer(client, header):
    headers = {} if header is None else {'Authorization': header}
    response = client.get('/auth/me', headers=headers)
    assert response.status_code == 401
    assert response.json() == {'detail': 'Credenciales no válidas'}
    assert response.headers['www-authenticate'] == 'Bearer'


@pytest.mark.parametrize('case', ['expired', 'other_key', 'tampered', 'missing_subject', 'wrong_algorithm'])
def test_me_rejects_invalid_signed_tokens(client, account, auth_runtime, case):
    now = int(datetime.now(timezone.utc).timestamp())
    key = auth_runtime[0].JWT_SECRET_KEY.get_secret_value()
    claims = {'sub': str(account.id), 'iat': now, 'exp': now + 1800}
    algorithm = 'HS256'
    if case == 'expired':
        claims.update(iat=now-1800, exp=now-1)
    elif case == 'missing_subject':
        del claims['sub']
    elif case == 'other_key':
        key = 'otra-clave-ficticia-para-pruebas-' + 'y' * 32
    elif case == 'wrong_algorithm':
        algorithm = 'HS384'
    token = jwt.encode(claims, key, algorithm=algorithm)
    if case == 'tampered':
        altered = jwt.encode({**claims, 'sub': '9223372036854775807'}, key, algorithm='HS256')
        header, _, signature = token.split('.')
        token = '.'.join([header, altered.split('.')[1], signature])
    response = client.get('/auth/me', headers={'Authorization': 'Bearer ' + token})
    assert response.status_code == 401
    assert response.json() == {'detail': 'Credenciales no válidas'}
    assert token not in response.text and key not in response.text


def test_me_rejects_token_for_nonexistent_account(client, auth_runtime):
    assert client.get('/auth/me', headers=authorization(9223372036854775807, auth_runtime[0])).status_code == 401


def test_me_checks_current_account_state_after_token_was_issued(client, db_session, account, auth_runtime):
    headers = authorization(account.id, auth_runtime[0])
    assert client.get('/auth/me', headers=headers).status_code == 200
    db_session.execute(update(Usuario).where(Usuario.id == account.id).values(activo=False).execution_options(synchronize_session=False))
    db_session.commit()
    assert client.get('/auth/me', headers=headers).status_code == 401


def test_me_checks_current_commercial_customer_state(client, db_session, account, auth_runtime):
    account.rol = 'cliente'
    account.cliente = Cliente(nombre='Mi ficha', email='mi.cuenta@example.com')
    db_session.commit()
    headers = authorization(account.id, auth_runtime[0])
    assert client.get('/auth/me', headers=headers).status_code == 200
    db_session.execute(update(Cliente).where(Cliente.id == account.cliente_id).values(activo=False).execution_options(synchronize_session=False))
    db_session.commit()
    assert client.get('/auth/me', headers=headers).status_code == 401


def test_me_returns_current_role_instead_of_trusting_token_role(client, db_session, account, auth_runtime):
    now = int(datetime.now(timezone.utc).timestamp())
    token = jwt.encode({'sub': str(account.id), 'iat': now, 'exp': now + 1800, 'rol': 'admin'}, auth_runtime[0].JWT_SECRET_KEY.get_secret_value(), algorithm='HS256')
    account.rol = 'operador'
    db_session.commit()
    response = client.get('/auth/me', headers={'Authorization': 'Bearer ' + token})
    assert response.status_code == 200 and response.json()['rol'] == 'operador'


def test_me_cannot_select_another_account_and_does_not_modify_records(client, db_session, account, auth_runtime):
    other = Usuario(nombre='Otra cuenta', email='otra.cuenta@example.com', password_hash='otro_hash_ficticio', rol='operador')
    db_session.add(other)
    db_session.commit()
    before = (account.id, account.password_hash, account.rol, account.activo)
    response = client.get(f'/auth/me?user_id={other.id}', headers=authorization(account.id, auth_runtime[0]))
    assert response.status_code == 200 and response.json()['id'] == account.id
    db_session.expunge_all()
    current = db_session.get(Usuario, before[0])
    assert (current.id, current.password_hash, current.rol, current.activo) == before
    assert db_session.scalar(select(func.count()).select_from(Usuario)) == 2


def test_me_rejects_token_when_account_has_been_removed(client, db_session, account, auth_runtime):
    headers = authorization(account.id, auth_runtime[0])
    db_session.delete(account)
    db_session.commit()
    assert client.get('/auth/me', headers=headers).status_code == 401


def test_swagger_uses_password_flow_only_on_authenticated_route(client):
    specification = client.get('/openapi.json').json()
    scheme = specification['components']['securitySchemes']['AccesoJWT']
    assert scheme['type'] == 'oauth2'
    assert scheme['flows']['password']['tokenUrl'] == 'auth/token'
    assert specification['paths']['/auth/me']['get']['security'] == [{'AccesoJWT': []}]
    assert 'security' not in specification['paths']['/auth/registro']['post']
    assert 'security' not in specification['paths']['/auth/token']['post']
    assert {'200', '401'}.issubset(specification['paths']['/auth/me']['get']['responses'])
