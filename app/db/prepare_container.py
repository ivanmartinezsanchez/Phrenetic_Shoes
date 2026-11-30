"""Preparación explícita y repetible solo del PostgreSQL de este Compose."""
import argparse
import os

import psycopg
from psycopg import sql
from app.config.settings import Settings
from app.db.session import build_database_url
from app.db.schema import prepare_schema


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Preparar exclusivamente phrenetic_container")
    parser.add_argument("--apply", action="store_true", required=True)
    parser.parse_args(argv)
    try:
        settings = Settings()
        if (os.environ.get("PHRENETIC_CONTAINER") != "1" or settings.DB_HOST != "db"
                or settings.DB_NAME != "phrenetic_container" or settings.DB_USER != "postgres"):
            raise ValueError("Destino de contenedor inesperado")
        password = os.environ.get("APP_DB_PASSWORD", "")
        if len(password) < 32:
            raise ValueError("Falta la contraseña de la cuenta de aplicación")
        args = build_database_url(settings, settings.DB_NAME).translate_connect_args(username="user", database="dbname")
        with psycopg.connect(**args, autocommit=True, connect_timeout=5) as connection:
            if connection.execute("SELECT current_database()").fetchone()[0] != "phrenetic_container":
                raise ValueError("Base no autorizada")
            connection.execute("SELECT pg_advisory_lock(733912, 3)")
            try:
                prepare_schema(connection)
                role = connection.execute("SELECT 1 FROM pg_roles WHERE rolname='phrenetic_app'").fetchone()
                action = "CREATE" if role is None else "ALTER"
                connection.execute(sql.SQL(action + " ROLE phrenetic_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD {}").format(sql.Literal(password)))
                connection.execute("GRANT CONNECT ON DATABASE phrenetic_container TO phrenetic_app")
                connection.execute("GRANT USAGE ON SCHEMA public TO phrenetic_app")
                connection.execute("GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO phrenetic_app")
                connection.execute("GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO phrenetic_app")
            finally:
                connection.execute("SELECT pg_advisory_unlock(733912, 3)")
        print("Esquema Docker preparado; cuenta de aplicación sin permisos de administración.")
        return 0
    except Exception:
        print("No se ha preparado el esquema Docker. Revisar destino y secretos; no se han borrado datos.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
