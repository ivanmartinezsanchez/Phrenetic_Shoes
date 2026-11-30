"""Preparar el esquema de phrenetic_test desde la raíz del proyecto."""

from pathlib import Path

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


def _prepare_schema(connection: psycopg.Connection) -> None:
    """Inicializar o ampliar; el llamador debe verificar y aislar el destino."""
    folder = Path(__file__).resolve().parents[2] / "database"
    tables = {
        row[0] for row in connection.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
        )
    }
    expected = {"clientes", "productos", "variantes", "pedidos", "detalles_pedido"}
    if not tables:
        connection.execute((folder / "001_esquema.sql").read_text(encoding="utf-8"), prepare=False)
    elif not expected.issubset(tables):
        raise RuntimeError("El esquema de pruebas existente está incompleto.")
    trigger = connection.execute(
        "SELECT 1 FROM pg_trigger "
        "WHERE tgrelid = 'public.variantes'::regclass "
        "AND tgname = 'trg_sku_variante' AND NOT tgisinternal"
    ).fetchone()
    if trigger is None:
        raise RuntimeError("Falta el trigger de SKU en la base de pruebas.")
    if "usuarios" not in tables:
        connection.execute((folder / "004_usuarios.sql").read_text(encoding="utf-8"), prepare=False)
    columns = {
        row[0]: row[1:] for row in connection.execute(
            "SELECT column_name, data_type, is_nullable, character_maximum_length "
            "FROM information_schema.columns "
            "WHERE table_schema='public' AND table_name='usuarios'"
        )
    }
    expected_columns = {
        "id": ("bigint", "NO", None),
        "nombre": ("character varying", "NO", 120),
        "email": ("character varying", "NO", 254),
        "password_hash": ("text", "NO", None),
        "rol": ("character varying", "NO", 20),
        "activo": ("boolean", "NO", None),
        "fecha_creacion": ("timestamp with time zone", "NO", None),
        "cliente_id": ("bigint", "YES", None),
    }
    constraints = {
        row[0] for row in connection.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid='public.usuarios'::regclass"
        )
    }
    required_constraints = {
        "usuarios_pkey", "usuarios_nombre_check", "usuarios_email_check",
        "usuarios_email_key", "usuarios_password_hash_check", "usuarios_rol_check",
        "usuarios_cliente_id_key", "usuarios_cliente_id_fkey", "usuarios_rol_cliente_check",
    }
    base_columns = {key:value for key,value in columns.items() if key != "fecha_expiracion"}
    if base_columns != expected_columns or not required_constraints.issubset(constraints):
        raise RuntimeError("La tabla usuarios existente no corresponde al esquema esperado.")


    if "fecha_expiracion" not in columns:
        connection.execute((folder / "008_cuentas_temporales_mfa.sql").read_text(encoding="utf-8"),prepare=False)
    elif columns["fecha_expiracion"] != ("timestamp with time zone", "YES", None):
        raise RuntimeError("Caducidad de cuentas incompatible")

    if "notificaciones" not in tables:
        connection.execute((folder / "006_notificaciones.sql").read_text(encoding="utf-8"), prepare=False)

    retry_column = connection.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema='public' "
        "AND table_name='notificaciones' AND column_name='proximo_intento'"
    ).fetchone()
    if retry_column is None:
        connection.execute((folder / "007_reintentos_notificaciones.sql").read_text(encoding="utf-8"), prepare=False)

    # Actualización repetible del mapa SKU y del nombre del modelo.
    connection.execute((folder / "005_cristianvarela.sql").read_text(encoding="utf-8"), prepare=False)


if __name__ == "__main__":
    try:
        prepare_test_database()
    except Exception as error:
        print("Preparación de pruebas fallida:", type(error).__name__)
        print("Comprueba la conexión local y los permisos para crear phrenetic_test.")
        raise SystemExit(1)
