from contextlib import contextmanager
from types import SimpleNamespace
import warnings

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.commands import crear_admin as command
from app.modelos import Cliente, Usuario
from app.utils.passwords import verify_password

TEST_PASSWORD = 'Clave ficticia larga solo para pruebas 2026'


@pytest.fixture
def admin_cli(monkeypatch, db_session):
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(command, 'Settings', lambda: SimpleNamespace(DB_NAME='phrenetic_test'))

    @contextmanager
    def session_context():
        yield db_session

    monkeypatch.setattr(command, 'get_session_factory', lambda: session_context)

    def run(name='  Administrador de prueba  ', email='  ADMIN.NUEVO@EXAMPLE.COM  ', passwords=None):
        answers = iter([name, email])
        secrets = iter(passwords if passwords is not None else [TEST_PASSWORD, TEST_PASSWORD])
        monkeypatch.setattr('builtins.input', lambda prompt: next(answers))
        monkeypatch.setattr(command, 'getpass', lambda prompt: next(secrets))
        return command.main()

    return run


def count_users(session):
    return session.scalar(select(func.count()).select_from(Usuario))


def test_admin_creation_normalizes_identity_and_stores_only_hash(admin_cli, db_session, capsys):
    assert admin_cli() == 0
    output = capsys.readouterr()
    user = db_session.scalar(select(Usuario))
    assert user.nombre == 'Administrador de prueba'
    assert user.email == 'admin.nuevo@example.com'
    assert user.rol == 'admin' and user.activo is True and user.cliente_id is None
    assert user.password_hash.startswith('$argon2id$')
    assert verify_password(TEST_PASSWORD, user.password_hash)
    assert count_users(db_session) == 1
    assert 'Administrador creado correctamente' in output.out
    assert TEST_PASSWORD not in output.out + output.err
    assert user.password_hash not in output.out + output.err


@pytest.mark.parametrize('role', ['admin', 'operador', 'cliente'])
@pytest.mark.parametrize('active', [True, False])
def test_existing_account_is_not_modified_or_promoted(admin_cli, db_session, capsys, role, active):
    customer = Cliente(nombre='Cliente existente', email='cliente.existente@example.com')
    old = Usuario(nombre='Cuenta existente', email='admin.nuevo@example.com',
                  password_hash='hash_ficticio_previo', rol=role, activo=active,
                  cliente=customer if role == 'cliente' else None)
    db_session.add(old)
    db_session.commit()
    old_id, customer_id = old.id, old.cliente_id
    assert admin_cli() == 1
    db_session.expunge_all()
    saved = db_session.get(Usuario, old_id)
    assert (saved.nombre, saved.password_hash, saved.rol, saved.activo, saved.cliente_id) == ('Cuenta existente', 'hash_ficticio_previo', role, active, customer_id)
    assert count_users(db_session) == 1
    output = capsys.readouterr()
    assert 'El correo ya tiene una cuenta' in output.out
    assert TEST_PASSWORD not in output.out + output.err
    assert 'hash_ficticio_previo' not in output.out + output.err


def test_password_confirmation_mismatch_creates_nothing(admin_cli, db_session, capsys):
    assert admin_cli(passwords=[TEST_PASSWORD, 'Confirmación ficticia diferente']) == 1
    assert count_users(db_session) == 0
    output = capsys.readouterr()
    assert 'no coinciden' in output.out
    assert TEST_PASSWORD not in output.out + output.err


@pytest.mark.parametrize('password', ['corta', 'x' * 129, ' ' * 20, 'a' * 15 + '\x00'])
def test_invalid_admin_password_creates_nothing(admin_cli, db_session, password, capsys):
    assert admin_cli(passwords=[password, password]) == 1
    assert count_users(db_session) == 0
    output = capsys.readouterr()
    assert '15 y 128' in output.out
    assert password not in output.out + output.err


@pytest.mark.parametrize('name,email', [('', 'ok@example.com'), ('x' * 121, 'ok@example.com'), ('Nombre\x00', 'ok@example.com'), ('Correcto', 'incorrecto'), ('Correcto', '')])
def test_invalid_identity_creates_nothing(admin_cli, db_session, name, email):
    assert admin_cli(name=name, email=email) == 1
    assert count_users(db_session) == 0


def test_non_interactive_terminal_refuses_password_input(monkeypatch, capsys):
    monkeypatch.setattr(command.sys, 'stdin', SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(command, 'getpass', lambda prompt: pytest.fail('No debe solicitar contraseña'))
    monkeypatch.setattr(command, 'get_session_factory', lambda: pytest.fail('No debe abrir sesión'))
    assert command.main() == 1
    assert 'terminal interactiva' in capsys.readouterr().out


def test_getpass_warning_cancels_without_visible_fallback(admin_cli, db_session, monkeypatch, capsys):
    admin_cli  # La fixture ya sustituye destino y sesión por phrenetic_test.
    answers = iter(['Nombre', 'correo@example.com'])
    monkeypatch.setattr('builtins.input', lambda prompt: next(answers))
    def unsupported_terminal(prompt):
        warnings.warn('No se puede ocultar', command.GetPassWarning)
        pytest.fail('No debe continuar con entrada visible')
    monkeypatch.setattr(command, 'getpass', unsupported_terminal)
    assert command.main() == 1
    assert count_users(db_session) == 0
    assert 'No se puede ocultar' in capsys.readouterr().out


def test_failed_commit_rolls_back_and_does_not_print_exception(admin_cli, db_session, monkeypatch, capsys):
    private_error = 'Detalle interno ficticio que no debe salir'
    def fail_commit():
        db_session.flush()
        raise SQLAlchemyError(private_error)
    monkeypatch.setattr(db_session, 'commit', fail_commit)
    assert admin_cli() == 1
    assert count_users(db_session) == 0
    output = capsys.readouterr()
    assert private_error not in output.out + output.err
    assert TEST_PASSWORD not in output.out + output.err
    assert '$argon2id$' not in output.out + output.err
