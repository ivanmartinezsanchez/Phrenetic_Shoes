"""Peticiones HTTP simultáneas con transacciones independientes en phrenetic_test."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_staff
from app.api.variantes import router
from app.db.testing import verify_test_connection
from app.modelos import Producto, Variante
from app.utils.exceptions import register_exception_handlers


@pytest.fixture
def concurrent_stock_api(test_engine):
    # Las conexiones de dos peticiones necesitan ver registros confirmados.
    # Solo esta fixture confirma datos temporales y elimina sus propios IDs.
    with test_engine.begin() as connection:
        verify_test_connection(connection)
        with Session(bind=connection) as session:
            product = Producto(nombre="CristianVarela", precio=Decimal("49.90"))
            variant = Variante(producto=product, talla="36", color="verde", stock=5)
            session.add(variant)
            session.flush()
            product_id, variant_id = product.id, variant.id

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)

    def independent_session():
        with Session(test_engine, expire_on_commit=False, autoflush=False) as session:
            verify_test_connection(session.connection())
            session.execute(text("SET LOCAL lock_timeout = '5s'"))
            session.execute(text("SET LOCAL statement_timeout = '10s'"))
            try:
                yield session
            except Exception:
                session.rollback()
                raise

    # Estas pruebas aíslan los bloqueos; test_permissions verifica la autorización real.
    app.dependency_overrides[require_staff] = lambda: None
    app.dependency_overrides[get_db] = independent_session
    try:
        yield app, variant_id
    finally:
        with test_engine.begin() as connection:
            verify_test_connection(connection)
            connection.execute(delete(Variante).where(Variante.id == variant_id))
            connection.execute(delete(Producto).where(Producto.id == product_id))


@pytest.mark.parametrize("operations, statuses, final_stock", [
    ([("reposiciones", 3), ("reposiciones", 4)], [200, 200], 12),
    ([("ajustes", -4), ("ajustes", -4)], [200, 409], 1),
    ([("reposiciones", 3), ("ajustes", -2)], [200, 200], 6),
])
def test_concurrent_http_stock_changes(concurrent_stock_api, test_engine, operations, statuses, final_stock):
    app, variant_id = concurrent_stock_api
    start = Barrier(2)

    def request(operation):
        endpoint, quantity = operation
        with TestClient(app) as client:
            start.wait(timeout=10)
            return client.post(f"/variantes/{variant_id}/{endpoint}", json={"cantidad": quantity}).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        actual_statuses = list(executor.map(request, operations))
    assert sorted(actual_statuses) == statuses
    with test_engine.connect() as connection:
        verify_test_connection(connection)
        assert connection.scalar(select(Variante.stock).where(Variante.id == variant_id)) == final_stock
