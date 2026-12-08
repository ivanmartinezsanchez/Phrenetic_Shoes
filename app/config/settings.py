from urllib.parse import urlsplit
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Zapateria_Phrenetic"
    APP_VERSION: str = "0.1.0"
    APP_DESCRIPTION: str = "API de PhreneticShoes"

    DB_HOST: str = Field(min_length=1)
    DB_PORT: int = Field(ge=1, le=65535)
    DB_NAME: str = Field(min_length=1)
    DB_USER: str = Field(min_length=1)
    DB_PASSWORD: SecretStr = Field(min_length=1)

    DB_SSLMODE: Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"] = "prefer"
    DB_SSLROOTCERT: str = ""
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


class CacheSettings(BaseSettings):
    """Caché opcional, sin depender de PostgreSQL ni de la configuración JWT."""

    CACHE_ENABLED: bool = False
    CACHE_NAMESPACE: str = Field(default="phrenetic:dev", pattern=r"^[a-zA-Z0-9:_-]{1,80}$")
    CACHE_REDIS_URL: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    TEST_CACHE_REDIS_URL: SecretStr = SecretStr("redis://127.0.0.1:6380/0")
    CACHE_TIMEOUT_SECONDS: float = Field(default=0.2, gt=0, le=2, allow_inf_nan=False)
    CACHE_TTL_SECONDS: int = Field(default=30, ge=1, le=300)

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore",
        hide_input_in_errors=True,
    )

    @field_validator("CACHE_REDIS_URL", "TEST_CACHE_REDIS_URL")
    @classmethod
    def validate_redis_url(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        try:
            url = urlsplit(raw)
            valid = (
                raw == raw.strip() and not any(char.isspace() or ord(char) < 32 for char in raw)
                and url.scheme in {"redis", "rediss"} and bool(url.hostname)
                and (url.port is None or 1 <= url.port <= 65535)
                and not url.query and not url.fragment
                and (url.path in {"", "/"} or (
                    url.path.startswith("/") and url.path[1:].isascii()
                    and url.path[1:].isdecimal() and 0 <= int(url.path[1:]) <= 15
                ))
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("Se requiere URL redis/rediss válida, base 0–15 y sin parámetros adicionales")
        return value

    @model_validator(mode="after")
    def separate_test_target(self):
        def target(value: SecretStr):
            url = urlsplit(value.get_secret_value())
            host = url.hostname.lower()
            if host in {"localhost", "127.0.0.1", "::1"}:
                host = "loopback"
            return host, url.port or 6379, int(url.path.strip("/") or "0")

        if target(self.CACHE_REDIS_URL) == target(self.TEST_CACHE_REDIS_URL):
            raise ValueError("Desarrollo y pruebas deben usar destinos Redis distintos")
        return self


class EventSettings(BaseSettings):
    WS_ENABLED: bool = False
    WS_ALLOWED_ORIGINS: tuple[str, ...] = ("http://127.0.0.1:8011", "http://localhost:8011")
    WS_AUTH_TIMEOUT_SECONDS: float = Field(default=5, gt=0, le=10, allow_inf_nan=False)
    WS_RECHECK_SECONDS: float = Field(default=5, gt=0, le=60, allow_inf_nan=False)
    WS_SEND_TIMEOUT_SECONDS: float = Field(default=1, gt=0, le=5, allow_inf_nan=False)
    WS_MAX_CONNECTIONS: int = Field(default=64, ge=1, le=128)

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True,
    )

    @field_validator("WS_ALLOWED_ORIGINS")
    @classmethod
    def validate_origins(cls, origins):
        if not origins or len(origins) > 20:
            raise ValueError("Configurar entre 1 y 20 orígenes concretos")
        for origin in origins:
            url = urlsplit(origin)
            if (url.scheme not in {"http", "https"} or not url.hostname
                    or url.path or url.query or url.fragment or url.username or url.password
                    or any(char.isspace() for char in origin) or "*" in origin):
                raise ValueError("Usar orígenes http/https exactos, sin comodines ni rutas")
            if url.port is not None and not 1 <= url.port <= 65535:
                raise ValueError("Puerto de origen inválido")
        return origins


class NotificationSettings(BaseSettings):
    """Primera integración limitada a destinatarios de pruebas, sin envíos masivos."""

    NOTIFICATIONS_ENABLED: bool = False
    NOTIFICATIONS_TEST_TO: str = ""
    RESEND_API_KEY: SecretStr = SecretStr("")
    NOTIFICATIONS_TIMEOUT_SECONDS: float = Field(default=5, gt=0, le=10, allow_inf_nan=False)
    NOTIFICATIONS_MAX_ATTEMPTS: int = Field(default=4, ge=1, le=8)
    NOTIFICATIONS_RETRY_BASE_SECONDS: int = Field(default=60, ge=10, le=3600)
    NOTIFICATIONS_LEASE_SECONDS: int = Field(default=120, ge=60, le=600)
    NOTIFICATIONS_POLL_SECONDS: int = Field(default=5, ge=1, le=60)

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True,
    )

    @field_validator("NOTIFICATIONS_TEST_TO")
    @classmethod
    def validate_test_recipient(cls, value: str) -> str:
        from pydantic import TypeAdapter, EmailStr
        if not value:
            return value
        return str(TypeAdapter(EmailStr).validate_python(value)).lower()

    @field_validator("RESEND_API_KEY")
    @classmethod
    def validate_resend_key(cls, value: SecretStr) -> SecretStr:
        import re
        raw = value.get_secret_value()
        if raw and not re.fullmatch(r"re_[A-Za-z0-9_-]{20,}", raw):
            raise ValueError("La clave de Resend no tiene un formato válido")
        return value

    @model_validator(mode="after")
    def require_test_recipient(self):
        if self.NOTIFICATIONS_ENABLED and not self.NOTIFICATIONS_TEST_TO:
            raise ValueError("Configura el destinatario de pruebas antes de activar los avisos")
        if self.NOTIFICATIONS_LEASE_SECONDS < 4 * self.NOTIFICATIONS_TIMEOUT_SECONDS + 10:
            raise ValueError("La reserva debe superar el presupuesto de timeout de la petición")
        return self


class MFASettings(BaseSettings):
    MFA_EMAIL_TRANSPORT: Literal["smtp", "gmail_api"] = "smtp"
    MFA_GMAIL_CLIENT_ID: SecretStr = SecretStr("")
    MFA_GMAIL_CLIENT_SECRET: SecretStr = SecretStr("")
    MFA_GMAIL_REFRESH_TOKEN: SecretStr = SecretStr("")
    MFA_REQUIRED: bool = True
    MFA_SMTP_USER: str = ""
    MFA_SMTP_PASSWORD: SecretStr = SecretStr("")
    MFA_SMTP_TIMEOUT_SECONDS: float = Field(default=5, gt=0, le=10, allow_inf_nan=False)
    model_config = SettingsConfigDict(env_file=".env",env_file_encoding="utf-8",extra="ignore",hide_input_in_errors=True)

    @field_validator('MFA_SMTP_USER')
    @classmethod
    def sender(cls,value):
        from pydantic import EmailStr,TypeAdapter
        if not value:return value
        value=str(TypeAdapter(EmailStr).validate_python(value)).lower()
        if not value.endswith('@gmail.com'):raise ValueError('Configurar una cuenta Gmail para el envío')
        return value


    @field_validator("MFA_GMAIL_CLIENT_ID", "MFA_GMAIL_CLIENT_SECRET", "MFA_GMAIL_REFRESH_TOKEN")
    @classmethod
    def oauth_value(cls, value):
        raw = value.get_secret_value()
        if len(raw) > 8192 or any(char.isspace() for char in raw) or "\x00" in raw:
            raise ValueError("Credencial OAuth inválida")
        return value


class CleanupSettings(BaseSettings):
    CLEANUP_ENABLED: bool = True
    CLEANUP_INTERVAL_SECONDS: int = Field(default=60, ge=10, le=3600)
    CLEANUP_BATCH_SIZE: int = Field(default=100, ge=1, le=1000)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
