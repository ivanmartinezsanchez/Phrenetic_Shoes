"""Destino protegido para la infraestructura PostgreSQL de pruebas."""

from sqlalchemy import Connection, URL, text

from app.config.settings import Settings
from app.db.session import build_database_url

TEST_DATABASE_NAME = "phrenetic_test"


def get_test_database_url(settings: Settings) -> URL:
    if (
        settings.TEST_DATABASE_NAME != TEST_DATABASE_NAME
        or settings.DB_NAME == settings.TEST_DATABASE_NAME
    ):
        raise ValueError("Las pruebas requieren phrenetic_test separada de desarrollo.")
    return build_database_url(settings, TEST_DATABASE_NAME)


def verify_test_connection(connection: Connection) -> None:
    if connection.scalar(text("SELECT current_database()")) != TEST_DATABASE_NAME:
        raise RuntimeError("La conexión efectiva no corresponde a phrenetic_test.")
