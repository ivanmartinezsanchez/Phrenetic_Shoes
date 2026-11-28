import pytest
from pydantic import ValidationError

from app.config.settings import Settings


def test_settings_reads_values_and_hides_password():
    settings = Settings(
        _env_file=None,
        DB_HOST="localhost",
        DB_PORT=5432,
        DB_NAME="phrenetic_test",
        DB_USER="usuario_prueba",
        DB_PASSWORD="clave_ficticia",
    )

    assert settings.DB_NAME == "phrenetic_test"
    assert settings.DB_PORT == 5432
    assert "clave_ficticia" not in repr(settings)


def test_settings_rejects_invalid_port():
    with pytest.raises(ValidationError, match="DB_PORT"):
        Settings(
            _env_file=None,
            DB_HOST="localhost",
            DB_PORT=70000,
            DB_NAME="phrenetic_test",
            DB_USER="usuario_prueba",
            DB_PASSWORD="clave_ficticia",
        )


from app.config.settings import JWTSettings

TEST_JWT_SECRET = 'clave-ficticia-de-tests-sin-uso-real-' + 'x' * 32


@pytest.fixture
def jwt_environment(monkeypatch):
    monkeypatch.delenv('JWT_SECRET_KEY', raising=False)
    monkeypatch.delenv('JWT_ACCESS_TOKEN_MINUTES', raising=False)


def test_jwt_settings_default_duration_and_hidden_secret(jwt_environment):
    settings = JWTSettings(_env_file=None, JWT_SECRET_KEY=TEST_JWT_SECRET)
    assert settings.JWT_ACCESS_TOKEN_MINUTES == 30
    assert settings.JWT_SECRET_KEY.get_secret_value() == TEST_JWT_SECRET
    assert TEST_JWT_SECRET not in repr(settings)
    assert TEST_JWT_SECRET not in settings.model_dump_json()


def test_jwt_settings_requires_secret(jwt_environment):
    with pytest.raises(ValidationError):
        JWTSettings(_env_file=None)


@pytest.mark.parametrize('secret', [
    '', 'x' * 31, ' ' * 64, ' ' + 'x' * 64, 'x' * 64 + ' ',
    'x' * 32 + '\x00', 'CAMBIAR_EN_EL_ARCHIVO_LOCAL', None,
])
def test_jwt_settings_rejects_invalid_secret(jwt_environment, secret):
    with pytest.raises(ValidationError) as error:
        JWTSettings(_env_file=None, JWT_SECRET_KEY=secret)
    if isinstance(secret, str) and secret.strip():
        assert secret not in str(error.value)


@pytest.mark.parametrize('duration,expected', [(1, 1), (30, 30), (1440, 1440), ('30', 30)])
def test_jwt_settings_valid_duration(jwt_environment, duration, expected):
    settings = JWTSettings(_env_file=None, JWT_SECRET_KEY=TEST_JWT_SECRET,
                           JWT_ACCESS_TOKEN_MINUTES=duration)
    assert settings.JWT_ACCESS_TOKEN_MINUTES == expected


@pytest.mark.parametrize('duration', [0, -1, 1441, True, False, 1.5, 30.0, '30.0', 'abc', '', None])
def test_jwt_settings_rejects_invalid_duration(jwt_environment, duration):
    with pytest.raises(ValidationError):
        JWTSettings(_env_file=None, JWT_SECRET_KEY=TEST_JWT_SECRET,
                    JWT_ACCESS_TOKEN_MINUTES=duration)


def test_jwt_settings_reads_environment(jwt_environment, monkeypatch):
    monkeypatch.setenv('JWT_SECRET_KEY', TEST_JWT_SECRET)
    monkeypatch.setenv('JWT_ACCESS_TOKEN_MINUTES', '45')
    settings = JWTSettings(_env_file=None)
    assert settings.JWT_SECRET_KEY.get_secret_value() == TEST_JWT_SECRET
    assert settings.JWT_ACCESS_TOKEN_MINUTES == 45


def test_jwt_settings_reads_separate_example_file(jwt_environment, tmp_path):
    config = tmp_path / '.env'
    config.write_text('JWT_SECRET_KEY=' + TEST_JWT_SECRET + '\nJWT_ACCESS_TOKEN_MINUTES=60\n', encoding='utf-8')
    settings = JWTSettings(_env_file=config)
    assert settings.JWT_SECRET_KEY.get_secret_value() == TEST_JWT_SECRET
    assert settings.JWT_ACCESS_TOKEN_MINUTES == 60
