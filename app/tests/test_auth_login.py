from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.modelos import Cliente, Usuario
from app.services import auth as auth_service
from app.utils.passwords import hash_password
from app.utils.tokens import decode_access_token

PASSWORD = '  Contraseña ficticia de login para tests  '


@pytest.fixture(autouse=True)
def configure_authentication(auth_runtime):
    return auth_runtime


@pytest.fixture
def login_user(db_session):
    user = Usuario(nombre='Login de prueba', email='login@example.com',
                   password_hash=hash_password(PASSWORD), rol='admin')
    db_session.add(user)
    db_session.commit()
    return user


def login(client, username='login@example.com', password=PASSWORD, **kwargs):
    return client.post('/auth/token', data={'username': username, 'password': password}, **kwargs)


@pytest.mark.parametrize('role', ['admin', 'operador', 'cliente'])
def test_active_roles_can_log_in(client, db_session, login_user, auth_runtime, role):
    login_user.rol = role
    if role == 'cliente':
        login_user.cliente = Cliente(nombre='Ficha de login', email='login@example.com')
    db_session.commit()
    response = login(client)
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['pragma'] == 'no-cache'
    data = response.json()
    assert set(data) == {'access_token', 'token_type', 'expires_in'}
    assert data['token_type'] == 'bearer' and data['expires_in'] == 1800
    assert decode_access_token(data['access_token'], settings=auth_runtime[0]) == login_user.id
    assert PASSWORD not in response.text and login_user.password_hash not in response.text


def test_login_normalizes_email_without_trimming_password(client, login_user):
    assert login(client, username='  LOGIN@EXAMPLE.COM  ').status_code == 200
    assert login(client, password=PASSWORD.strip()).status_code == 401


@pytest.mark.parametrize('scenario', ['missing', 'wrong_password', 'inactive_account', 'inactive_customer', 'invalid_hash'])
def test_login_rejections_have_same_public_response(client, db_session, login_user, scenario):
    username, password = 'login@example.com', PASSWORD
    if scenario == 'missing':
        username = 'inexistente@example.com'
    elif scenario == 'wrong_password':
        password = 'Otra contraseña ficticia incorrecta'
    elif scenario == 'inactive_account':
        login_user.activo = False
    elif scenario == 'inactive_customer':
        login_user.rol = 'cliente'
        login_user.cliente = Cliente(nombre='Ficha inactiva', email='login@example.com', activo=False)
    else:
        login_user.password_hash = 'hash_ficticio_no_valido'
    db_session.commit()
    response = login(client, username=username, password=password)
    assert response.status_code == 401
    assert response.json() == {'detail': 'Credenciales no válidas'}
    assert response.headers['www-authenticate'] == 'Bearer'
    assert PASSWORD not in response.text and password not in response.text


def test_missing_user_still_checks_a_dummy_hash(client, monkeypatch):
    verifier = Mock(wraps=auth_service.verify_password)
    monkeypatch.setattr(auth_service, 'verify_password', verifier)
    assert login(client, username='inexistente@example.com').status_code == 401
    verifier.assert_called_once_with(PASSWORD, auth_service._DUMMY_PASSWORD_HASH)


def test_login_does_not_change_user_or_create_records(client, db_session, login_user):
    before = (login_user.id, login_user.password_hash, login_user.rol, login_user.activo)
    assert login(client).status_code == 200
    db_session.expunge_all()
    after = db_session.get(Usuario, before[0])
    assert (after.id, after.password_hash, after.rol, after.activo) == before
    assert db_session.scalar(select(func.count()).select_from(Usuario)) == 1
    assert db_session.scalar(select(func.count()).select_from(Cliente)) == 0


@pytest.mark.parametrize('data', [{}, {'username': 'login@example.com'}, {'password': PASSWORD}, {'username': 'login@example.com', 'password': PASSWORD, 'grant_type': 'client_credentials'}])
def test_login_requires_valid_form(client, data):
    response = client.post('/auth/token', data=data)
    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_login_does_not_accept_json_instead_of_form(client):
    response = client.post('/auth/token', json={'username': 'login@example.com', 'password': PASSWORD})
    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_sixth_login_attempt_is_limited_and_window_expires(client, auth_runtime):
    clock = [100.0]
    auth_runtime[1].clock = lambda: clock[0]
    for _ in range(5):
        assert login(client, username='inexistente@example.com').status_code == 401
    limited = login(client, username='inexistente@example.com')
    assert limited.status_code == 429
    assert limited.headers['retry-after'] == '60'
    clock[0] += 60
    assert login(client, username='inexistente@example.com').status_code == 401


def test_successful_requests_also_count_towards_limit(client, login_user):
    for _ in range(5):
        assert login(client).status_code == 200
    assert login(client).status_code == 429


def test_forwarded_header_does_not_bypass_limit(client):
    for index in range(5):
        assert login(client, username='missing@example.com', headers={'X-Forwarded-For': f'198.51.100.{index}'}).status_code == 401
    assert login(client, headers={'X-Forwarded-For': '203.0.113.99'}).status_code == 429


def test_different_client_addresses_have_independent_limits(client):
    for _ in range(5):
        assert login(client, username='missing@example.com').status_code == 401
    assert login(client).status_code == 429
    with TestClient(app, client=('198.51.100.10', 50000)) as other:
        assert login(other, username='missing@example.com').status_code == 401


def test_invalid_forms_also_count_towards_limit(client):
    for _ in range(5):
        assert client.post('/auth/token', data={}).status_code == 422
    assert client.post('/auth/token', data={}).status_code == 429


def test_login_logs_only_static_success_message(client, login_user, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(auth_service, 'logger', logger)
    assert login(client, password='incorrecta').status_code == 401
    logger.info.assert_not_called()
    assert login(client).status_code == 200
    logger.info.assert_called_once_with('Sesión iniciada')


def test_login_documented_as_form_with_expected_responses(client):
    operation = client.get('/openapi.json').json()['paths']['/auth/token']['post']
    assert 'application/x-www-form-urlencoded' in operation['requestBody']['content']
    assert {'200', '401', '422', '429'}.issubset(operation['responses'])
