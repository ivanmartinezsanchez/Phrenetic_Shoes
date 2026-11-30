"""Preparar el esquema de phrenetic_test desde la raíz del proyecto."""

import psycopg
from psycopg import sql

from app.config.settings import Settings
from app.db.session import build_database_url
from app.db.testing import TEST_DATABASE_NAME, get_test_database_url


def prepare_test_database() -> None:
    settings = Settings()
    test_url = get_test_database_url(settings)
    maintenance_url = build_database_url(settings, "postgres")
    maintenance_args = maintenance_url.translate_connect_args(
        username="user", database="dbname"
    )
    with psycopg.connect(**maintenance_args, autocommit=True, connect_timeout=5) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DATABASE_NAME,)
        ).fetchone()
        if exists is None:
            try:
                connection.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DATABASE_NAME))
                )
            except psycopg.errors.DuplicateDatabase:
                pass

    test_args = test_url.translate_connect_args(username="user", database="dbname")
    with psycopg.connect(**test_args, autocommit=True, connect_timeout=5) as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != TEST_DATABASE_NAME:
            raise RuntimeError("Destino de pruebas inesperado.")
        connection.execute("SET search_path TO public, pg_catalog")
        connection.execute("SELECT pg_advisory_lock(733912, 2)")
        try:
            _prepare_schema(connection)
        finally:
            connection.execute("SELECT pg_advisory_unlock(733912, 2)")
    print("phrenetic_test preparada con el esquema de aplicación, avisos y trigger de SKU.")


from app.db.schema import prepare_schema as _prepare_schema


if __name__ == "__main__":
    try:
        prepare_test_database()
    except Exception as error:
        print("Preparación de pruebas fallida:", type(error).__name__)
        print("Comprueba la conexión local y los permisos para crear phrenetic_test.")
        raise SystemExit(1)
