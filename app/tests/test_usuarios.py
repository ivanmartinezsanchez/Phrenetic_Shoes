from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.modelos import Cliente, Usuario
from app.schemas.usuario import UsuarioRead

TEST_HASH = 'hash_ficticio_solo_para_pruebas_de_persistencia'


def account(**changes):
    return Usuario(nombre='Cuenta de prueba', email='usuario@example.com',
                   password_hash=TEST_HASH, **changes)


@pytest.mark.parametrize('role', ['admin', 'operador', 'cliente'])
def test_user_roles_defaults_and_relationships(db_session, role):
    customer = Cliente(nombre='Cliente de prueba', email='cliente@example.com')
    user = account(rol=role)
    if role == 'cliente':
        user.cliente = customer
    db_session.add_all([customer, user])
    db_session.flush()
    assert user.id > 0 and user.activo is True
    assert user.fecha_creacion.tzinfo is not None
    if role == 'cliente':
        assert customer.usuario is user and user.cliente_id == customer.id
    else:
        assert user.cliente is None and customer.usuario is None


@pytest.mark.parametrize('field,value,state', [
    ('nombre', '', '23514'), ('nombre', '   ', '23514'),
    ('email', '', '23514'), ('email', 'MAYUS@example.com', '23514'),
    ('email', ' usuario@example.com ', '23514'),
    ('password_hash', '', '23514'), ('password_hash', '   ', '23514'),
    ('rol', 'desconocido', '23514'),
    ('nombre', None, '23502'), ('email', None, '23502'),
    ('password_hash', None, '23502'), ('rol', None, '23502'),
])
def test_invalid_user_fields_rejected(db_session, field, value, state):
    user = account(rol='admin')
    setattr(user, field, value)
    with pytest.raises(IntegrityError) as error:
        with db_session.begin_nested():
            db_session.add(user)
            db_session.flush()
    assert error.value.orig.sqlstate == state


@pytest.mark.parametrize('role,linked', [('cliente', False), ('admin', True), ('operador', True)])
def test_role_requires_correct_customer_link(db_session, role, linked):
    customer = Cliente(nombre='Ficha', email='ficha@example.com')
    db_session.add(customer)
    db_session.flush()
    user = account(rol=role, cliente_id=customer.id if linked else None)
    with pytest.raises(IntegrityError) as error:
        with db_session.begin_nested():
            db_session.add(user)
            db_session.flush()
    assert error.value.orig.sqlstate == '23514'


def test_user_email_is_unique(db_session):
    db_session.add(account(rol='admin'))
    db_session.flush()
    with pytest.raises(IntegrityError) as error:
        with db_session.begin_nested():
            db_session.add(account(rol='operador'))
            db_session.flush()
    assert error.value.orig.sqlstate == '23505'


def test_customer_link_is_unique(db_session):
    customer = Cliente(nombre='Ficha', email='ficha@example.com')
    first = account(rol='cliente', cliente=customer)
    db_session.add(first)
    db_session.flush()
    second = account(rol='cliente', cliente_id=customer.id)
    second.email = 'otro@example.com'
    with pytest.raises(IntegrityError) as error:
        with db_session.begin_nested():
            db_session.add(second)
            db_session.flush()
    assert error.value.orig.sqlstate == '23505'


def test_user_requires_existing_customer(db_session):
    with pytest.raises(IntegrityError) as error:
        with db_session.begin_nested():
            db_session.add(account(rol='cliente', cliente_id=9223372036854775807))
            db_session.flush()
    assert error.value.orig.sqlstate == '23503'


def test_deleting_linked_customer_is_restricted(db_session):
    customer = Cliente(nombre='Ficha', email='ficha@example.com')
    user = account(rol='cliente', cliente=customer)
    db_session.add(user)
    db_session.flush()
    with pytest.raises(IntegrityError) as error:
        with db_session.begin_nested():
            db_session.delete(customer)
            db_session.flush()
    assert error.value.orig.sqlstate == '23001'


def test_customer_can_exist_without_account(db_session):
    customer = Cliente(nombre='Sin cuenta', email='sin.cuenta@example.com')
    db_session.add(customer)
    db_session.flush()
    assert customer.usuario is None


def test_deactivation_preserves_user_and_customer(db_session):
    customer = Cliente(nombre='Ficha', email='ficha@example.com')
    user = account(rol='cliente', cliente=customer)
    db_session.add(user)
    db_session.commit()
    user_id, customer_id = user.id, customer.id
    user.activo = False
    db_session.commit()
    db_session.expunge_all()
    saved = db_session.get(Usuario, user_id)
    assert saved.activo is False and saved.cliente_id == customer_id
    assert db_session.get(Cliente, customer_id) is not None


@pytest.mark.parametrize('role,customer_id', [('admin', None), ('operador', None), ('cliente', 42)])
def test_public_user_response_excludes_credentials(role, customer_id):
    user = account(rol=role, cliente_id=customer_id, id=1, activo=True,
                   fecha_creacion=datetime(2026, 11, 28, tzinfo=timezone.utc))
    response = UsuarioRead.model_validate(user)
    expected = {'id', 'nombre', 'email', 'rol', 'activo', 'fecha_creacion', 'cliente_id', 'fecha_expiracion'}
    assert set(response.model_dump()) == expected
    assert set(UsuarioRead.model_json_schema()['properties']) == expected
    assert TEST_HASH not in response.model_dump_json()
    assert 'password_hash' not in response.model_dump_json()
    assert user.password_hash == TEST_HASH
