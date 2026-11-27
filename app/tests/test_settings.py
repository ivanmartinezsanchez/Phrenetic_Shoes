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
