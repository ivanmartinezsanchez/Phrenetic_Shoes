"""Verifica instalación y evolución en bases temporales exclusivas de cada caso."""

from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest

from app.db.prepare_tests import _prepare_schema
from app.db.testing import verify_test_connection

FOLDER = Path(__file__).resolve().parents[2] / 'database'
OLD_TABLES = ('clientes', 'productos', 'variantes', 'pedidos', 'detalles_pedido')


@pytest.fixture
def temporary_users_database(test_engine):
    with test_engine.connect() as connection:
        verify_test_connection(connection)
    database = 'phrenetic_users_check_' + uuid4().hex[:12]
    assert database not in {'phrenetic_dev', 'phrenetic_test', 'postgres'}
    parameters = test_engine.url.translate_connect_args(username='user', database='dbname')
    parameters['dbname'] = 'postgres'
    created = False
    with psycopg.connect(**parameters, autocommit=True, connect_timeout=5) as maintenance:
        try:
            maintenance.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
            created = True
            parameters['dbname'] = database
            with psycopg.connect(**parameters, autocommit=True, connect_timeout=5) as connection:
                assert connection.execute('SELECT current_database()').fetchone()[0] == database
                connection.execute("SET lock_timeout='5s'")
                connection.execute("SET statement_timeout='10s'")
                yield connection
        finally:
            if created:
                maintenance.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(database)))


def execute_script(connection, name):
    connection.execute((FOLDER / name).read_text(encoding='utf-8'), prepare=False)


def snapshot(connection, tables=OLD_TABLES):
    return {name: connection.execute(sql.SQL('SELECT * FROM {} ORDER BY id').format(sql.Identifier(name))).fetchall() for name in tables}


def test_prepare_empty_schema_and_repeat_without_losing_accounts(temporary_users_database):
    connection = temporary_users_database
    _prepare_schema(connection)
    names = {row[0] for row in connection.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE'")}
    assert names == set(OLD_TABLES) | {'usuarios'}
    assert all(not rows for rows in snapshot(connection).values())
    assert connection.execute('SELECT count(*) FROM usuarios').fetchone()[0] == 0
    connection.execute("INSERT INTO usuarios(nombre,email,password_hash,rol) VALUES ('Prueba','prueba@example.com','hash_ficticio_solo_para_pruebas','admin')")
    before = snapshot(connection, (*OLD_TABLES, 'usuarios'))
    _prepare_schema(connection)
    assert snapshot(connection, (*OLD_TABLES, 'usuarios')) == before


def test_upgrade_preserves_previous_orders_prices_and_stock(temporary_users_database):
    connection = temporary_users_database
    execute_script(connection, '001_esquema.sql')
    execute_script(connection, '002_datos_ejemplo.sql')
    customer_id = connection.execute('SELECT id FROM clientes ORDER BY id LIMIT 1').fetchone()[0]
    variant_id, price = connection.execute('SELECT v.id,p.precio FROM variantes v JOIN productos p ON p.id=v.producto_id ORDER BY v.id LIMIT 1').fetchone()
    order_id = connection.execute('INSERT INTO pedidos(cliente_id) VALUES (%s) RETURNING id', (customer_id,)).fetchone()[0]
    connection.execute('INSERT INTO detalles_pedido(pedido_id,variante_id,cantidad,precio_unitario) VALUES (%s,%s,1,%s)', (order_id, variant_id, price))
    connection.execute('UPDATE variantes SET stock=stock-1 WHERE id=%s', (variant_id,))
    before = snapshot(connection)
    _prepare_schema(connection)
    assert snapshot(connection) == before
    assert connection.execute('SELECT count(*) FROM usuarios').fetchone()[0] == 0
    _prepare_schema(connection)
    assert snapshot(connection) == before


def test_incomplete_previous_schema_is_rejected_without_repair(temporary_users_database):
    connection = temporary_users_database
    connection.execute('CREATE TABLE clientes(id BIGINT PRIMARY KEY)')
    with pytest.raises(RuntimeError, match='incompleto'):
        _prepare_schema(connection)
    assert connection.execute("SELECT to_regclass('public.usuarios')").fetchone()[0] is None


def test_incompatible_users_table_is_rejected_without_recreation(temporary_users_database):
    connection = temporary_users_database
    execute_script(connection, '001_esquema.sql')
    connection.execute('CREATE TABLE usuarios(id BIGINT PRIMARY KEY)')
    connection.execute('INSERT INTO usuarios VALUES (123)')
    with pytest.raises(RuntimeError, match='no corresponde'):
        _prepare_schema(connection)
    assert connection.execute('SELECT * FROM usuarios').fetchall() == [(123,)]
