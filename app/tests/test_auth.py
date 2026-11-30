from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.auth import router
from app.api.dependencies import get_db
from app.db.testing import verify_test_connection
from app.modelos import Cliente, Usuario
from app.services import auth as auth_service
from app.utils.exceptions import register_exception_handlers
from app.utils.passwords import verify_password

PASSWORD = '  Una contraseña ficticia de registro  '
EMAIL = 'registro.nuevo@example.com'


def registration(**changes):
    return {'nombre': '  Registro de prueba  ', 'email': '  REGISTRO.NUEVO@EXAMPLE.COM  ',
            'password': PASSWORD, **changes}


def counts(session):
    return (session.scalar(select(func.count()).select_from(Cliente)),
            session.scalar(select(func.count()).select_from(Usuario)))


@pytest.mark.parametrize('phone', [None, '600123456'])
def test_registration_creates_linked_customer_and_account(client, db_session, phone):
    response = client.post('/auth/registro', json=registration(telefono=phone))
    assert response.status_code == 201
    data = response.json()
    assert set(data) == {'id', 'nombre', 'email', 'rol', 'activo', 'fecha_creacion', 'cliente_id', 'fecha_expiracion'}
    assert data['nombre'] == 'Registro de prueba' and data['email'] == EMAIL
    assert data['rol'] == 'cliente' and data['activo'] is True
    assert data['cliente_id'] is not None and data['fecha_creacion']
    assert 'password' not in response.text and 'access_token' not in response.text
    assert PASSWORD not in response.text and '$argon2id$' not in response.text
    db_session.expunge_all()
    user = db_session.get(Usuario, data['id'])
    customer = db_session.get(Cliente, data['cliente_id'])
    assert customer.nombre == user.nombre and customer.email == user.email == EMAIL
    assert customer.telefono == phone and customer.activo is True
    assert customer.usuario.id == user.id
    assert verify_password(PASSWORD, user.password_hash)
    assert not verify_password(PASSWORD.strip(), user.password_hash)
    assert counts(db_session) == (1, 1)


def test_registration_phone_is_optional(client, db_session):
    response = client.post('/auth/registro', json=registration())
    assert response.status_code == 201
    assert db_session.get(Cliente, response.json()['cliente_id']).telefono is None


@pytest.mark.parametrize('role', ['admin', 'operador', 'cliente'])
@pytest.mark.parametrize('active', [True, False])
def test_existing_user_is_not_promoted_or_modified(client, db_session, role, active):
    user = Usuario(nombre='Existente', email=EMAIL, password_hash='hash_ficticio_previo', rol=role, activo=active)
    if role == 'cliente':
        user.cliente = Cliente(nombre='Ficha existente', email=EMAIL, activo=active)
    db_session.add(user)
    db_session.commit()
    user_id, customer_id = user.id, user.cliente_id
    before = counts(db_session)
    response = client.post('/auth/registro', json=registration())
    assert response.status_code == 409
    assert response.json() == {'detail': auth_service.REGISTRATION_CONFLICT}
    db_session.expunge_all()
    saved = db_session.get(Usuario, user_id)
    assert (saved.nombre, saved.password_hash, saved.rol, saved.activo, saved.cliente_id) == ('Existente', 'hash_ficticio_previo', role, active, customer_id)
    assert counts(db_session) == before


@pytest.mark.parametrize('active', [True, False])
def test_existing_commercial_customer_is_not_linked_automatically(client, db_session, active):
    customer = Cliente(nombre='Ficha anterior', email=EMAIL, telefono='600123456', activo=active)
    db_session.add(customer)
    db_session.commit()
    customer_id = customer.id
    response = client.post('/auth/registro', json=registration())
    assert response.status_code == 409
    assert response.json() == {'detail': auth_service.REGISTRATION_CONFLICT}
    db_session.expunge_all()
    saved = db_session.get(Cliente, customer_id)
    assert (saved.nombre, saved.telefono, saved.activo) == ('Ficha anterior', '600123456', active)
    assert saved.usuario is None and counts(db_session) == (1, 0)


@pytest.mark.parametrize('changes', [
    {'rol': 'desconocido'}, {'cliente_id': 1}, {'activo': True}, {'password': 'corta'},
    {'password': None}, {'email': 'incorrecto'}, {'telefono': ''}, {'nombre': '   '},
])
def test_invalid_registration_creates_no_records(client, db_session, changes):
    response = client.post('/auth/registro', json=registration(**changes))
    assert response.status_code == 422
    assert counts(db_session) == (0, 0)
    assert PASSWORD not in response.text


def test_missing_password_is_rejected(client, db_session):
    body = registration()
    del body['password']
    assert client.post('/auth/registro', json=body).status_code == 422
    assert counts(db_session) == (0, 0)


def test_repeated_registration_does_not_leave_an_extra_customer(client, db_session):
    assert client.post('/auth/registro', json=registration()).status_code == 201
    assert client.post('/auth/registro', json=registration()).status_code == 409
    assert counts(db_session) == (1, 1)


def test_registration_failure_after_flush_rolls_back_both_records(client, db_session, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(auth_service, 'logger', logger)
    def fail_commit():
        db_session.flush()
        raise SQLAlchemyError('Fallo ficticio antes de confirmar')
    monkeypatch.setattr(db_session, 'commit', fail_commit)
    with pytest.raises(SQLAlchemyError, match='Fallo ficticio'):
        client.post('/auth/registro', json=registration())
    assert counts(db_session) == (0, 0)
    logger.info.assert_not_called()


def test_registration_logs_only_static_success_event(client, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(auth_service, 'logger', logger)
    assert client.post('/auth/registro', json=registration()).status_code == 201
    logger.info.assert_called_once_with('Cuenta registrada')


def test_registration_documented_with_complete_example(client):
    specification = client.get('/openapi.json').json()
    operation = specification['paths']['/auth/registro']['post']
    assert {'201', '409', '422'}.issubset(operation['responses'])
    example = specification['components']['schemas']['RegistroCreate']['examples'][0]
    assert {'nombre', 'email', 'password'}.issubset(example)


@pytest.fixture
def concurrent_registration_api(test_engine):
    with test_engine.connect() as connection:
        verify_test_connection(connection)
    email = 'registro-concurrente-' + uuid4().hex + '@example.com'
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)

    def independent_session():
        with Session(test_engine, expire_on_commit=False, autoflush=False) as session:
            verify_test_connection(session.connection())
            session.execute(text("SET LOCAL lock_timeout='5s'"))
            session.execute(text("SET LOCAL statement_timeout='10s'"))
            try:
                yield session
            except Exception:
                session.rollback()
                raise

    app.dependency_overrides[get_db] = independent_session
    try:
        yield app, email
    finally:
        with test_engine.begin() as connection:
            verify_test_connection(connection)
            connection.execute(delete(Usuario).where(Usuario.email == email))
            connection.execute(delete(Cliente).where(Cliente.email == email))


def test_simultaneous_registration_creates_one_account_and_one_customer(concurrent_registration_api, test_engine, monkeypatch):
    app, email = concurrent_registration_api
    ready_to_insert = Barrier(2)
    real_hash = auth_service.hash_password
    def synchronized_hash(password):
        result = real_hash(password)
        # Ambas peticiones ya han superado las comprobaciones previas.
        ready_to_insert.wait(timeout=10)
        return result
    monkeypatch.setattr(auth_service, 'hash_password', synchronized_hash)

    def register(_):
        with TestClient(app) as client:
            return client.post('/auth/registro', json=registration(email=email))

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(register, range(2)))
    assert sorted(response.status_code for response in responses) == [201, 409]
    assert next(r for r in responses if r.status_code == 409).json() == {'detail': auth_service.REGISTRATION_CONFLICT}
    with test_engine.connect() as connection:
        verify_test_connection(connection)
        assert connection.scalar(select(func.count()).select_from(Usuario).where(Usuario.email == email)) == 1
        assert connection.scalar(select(func.count()).select_from(Cliente).where(Cliente.email == email)) == 1
