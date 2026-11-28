from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Zapateria_Phrenetic"
    APP_VERSION: str = "0.1.0"
    APP_DESCRIPTION: str = "API de Zapatería Phrenetic"

    DB_HOST: str = Field(min_length=1)
    DB_PORT: int = Field(ge=1, le=65535)
    DB_NAME: str = Field(min_length=1)
    DB_USER: str = Field(min_length=1)
    DB_PASSWORD: SecretStr = Field(min_length=1)

    TEST_DATABASE_NAME: str = "phrenetic_test"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


class JWTSettings(BaseSettings):
    """Configuración de autenticación, independiente de la conexión PostgreSQL."""

    JWT_SECRET_KEY: SecretStr = Field(min_length=32)
    JWT_ACCESS_TOKEN_MINUTES: int = Field(default=30, ge=1, le=1440, strict=True)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if not secret.strip() or secret != secret.strip() or "\x00" in secret:
            raise ValueError("La clave JWT no puede tener espacios exteriores ni carácter nulo")
        return value

    @field_validator("JWT_ACCESS_TOKEN_MINUTES", mode="before")
    @classmethod
    def parse_minutes(cls, value: object) -> object:
        # Las variables de entorno llegan como texto. Convertir solo enteros
        # escritos con dígitos ASCII; no aceptar booleanos ni decimales.
        if isinstance(value, str):
            if not value.isascii() or not value.isdecimal():
                raise ValueError("La duración JWT debe ser un número entero de minutos")
            return int(value)
        return value
