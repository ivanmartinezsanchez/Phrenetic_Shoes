"""Pedidos y ajustes concurrentes sobre registros temporales de phrenetic_test."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_db, require_staff
from app.api.pedidos import router as order_router
from app.api.variantes import router as variant_router
from app.db.testing import verify_test_connection
from app.modelos import Cliente, DetallePedido, Pedido, Producto, Variante, Usuario
from app.utils.exceptions import register_exception_handlers


@pytest.fixture
def concurrent_order_api(test_engine):
    with test_engine.begin() as connection:
        verify_test_connection(connection)
        with Session(bind=connection) as session:
            customers = [Cliente(nombre="Concurrente", email=f"pedido.concurrente{i}@example.com") for i in range(2)]
            products = [Producto(nombre=name, precio=Decimal("49.90")) for name in ["CristianVarela", "WaveSound"]]
            variants = [Variante(producto=p, talla="36", color="verde", stock=5) for p in products]
            session.add_all(customers + variants)
            session.flush()
            customer_ids = [c.id for c in customers]
            product_ids = [p.id for p in products]
            variant_ids = [v.id for v in variants]

    app = FastAPI()
    app.include_router(order_router)
    app.include_router(variant_router)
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
    app.dependency_overrides[get_current_user] = lambda: Usuario(rol="admin", activo=True)
    app.dependency_overrides[get_db] = independent_session
    try:
        yield app, customer_ids, variant_ids
    finally:
        with test_engine.begin() as connection:
            verify_test_connection(connection)
            order_ids = select(Pedido.id).where(Pedido.cliente_id.in_(customer_ids))
            connection.execute(delete(DetallePedido).where(DetallePedido.pedido_id.in_(order_ids)))
            connection.execute(delete(Pedido).where(Pedido.cliente_id.in_(customer_ids)))
            connection.execute(delete(Variante).where(Variante.id.in_(variant_ids)))
            connection.execute(delete(Producto).where(Producto.id.in_(product_ids)))
            connection.execute(delete(Cliente).where(Cliente.id.in_(customer_ids)))


@pytest.mark.parametrize("scenario", ["competing_orders", "reversed_lines", "order_and_adjustment"])
def test_concurrent_orders_are_atomic(concurrent_order_api, test_engine, scenario):
    app, customers, variants = concurrent_order_api
    quantity = 1 if scenario == "reversed_lines" else 4
    first = {"cliente_id": customers[0], "lineas": [{"variante_id": variants[0], "cantidad": quantity}]}
    second = {"cliente_id": customers[1], "lineas": [{"variante_id": variants[0], "cantidad": quantity}]}
    if scenario == "reversed_lines":
        first["lineas"].append({"variante_id": variants[1], "cantidad": 1})
        second["lineas"].insert(0, {"variante_id": variants[1], "cantidad": 1})
    requests = [("/pedidos", first), ("/pedidos", second)]
    if scenario == "order_and_adjustment":
        requests[1] = (f"/variantes/{variants[0]}/ajustes", {"cantidad": -4})
    start = Barrier(2)

    def request(item):
        url, body = item
        with TestClient(app) as client:
            start.wait(timeout=10)
            return client.post(url, json=body).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(request, requests))
    if scenario == "reversed_lines":
        assert statuses == [201, 201]
        expected_stocks, expected_orders, expected_details = [3, 3], 2, 4
    elif scenario == "competing_orders":
        assert sorted(statuses) == [201, 409]
        expected_stocks, expected_orders, expected_details = [1, 5], 1, 1
    else:
        assert sorted(statuses) in ([200, 409], [201, 409])
        expected_stocks = [1, 5]
        expected_orders = expected_details = int(statuses[0] == 201)
    with test_engine.connect() as connection:
        verify_test_connection(connection)
        assert [connection.scalar(select(Variante.stock).where(Variante.id == id)) for id in variants] == expected_stocks
        assert connection.scalar(select(func.count()).select_from(Pedido)) == expected_orders
        assert connection.scalar(select(func.count()).select_from(DetallePedido)) == expected_details


def test_simultaneous_completion_changes_state_once(concurrent_order_api, test_engine):
    app, customers, variants = concurrent_order_api
    with TestClient(app) as client:
        created = client.post("/pedidos", json={"cliente_id": customers[0], "lineas": [{"variante_id": variants[0], "cantidad": 2}]})
    assert created.status_code == 201
    original = created.json()
    start = Barrier(2)

    def request(_):
        with TestClient(app) as client:
            start.wait(timeout=10)
            return client.post(f"/pedidos/{original['id']}/completar").status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(request, range(2)))
    assert sorted(statuses) == [200, 409]
    with test_engine.connect() as connection:
        verify_test_connection(connection)
        assert connection.scalar(select(Pedido.estado).where(Pedido.id == original["id"])) == "completado"
        assert connection.scalar(select(Variante.stock).where(Variante.id == variants[0])) == 3
        assert connection.scalar(select(Variante.stock).where(Variante.id == variants[1])) == 5
        assert connection.scalar(select(func.count()).select_from(DetallePedido)) == 1


@pytest.mark.parametrize("scenario", ["same_order", "complete_race", "replenishment", "different_orders"])
def test_cancellation_concurrency_returns_units_once(concurrent_order_api, test_engine, scenario):
    app, customers, variants = concurrent_order_api
    with TestClient(app) as client:
        created = client.post("/pedidos", json={"cliente_id": customers[0], "lineas": [{"variante_id": id, "cantidad": 1} for id in variants]})
        assert created.status_code == 201
        order_id = created.json()["id"]
        first_url = f"/pedidos/{order_id}/cancelar"
        second_url, second_body = first_url, None
        if scenario == "complete_race":
            second_url = f"/pedidos/{order_id}/completar"
        elif scenario == "replenishment":
            second_url, second_body = f"/variantes/{variants[0]}/reposiciones", {"cantidad": 3}
        elif scenario == "different_orders":
            other = client.post("/pedidos", json={"cliente_id": customers[1], "lineas": [{"variante_id": id, "cantidad": 1} for id in reversed(variants)]})
            assert other.status_code == 201
            second_url = f"/pedidos/{other.json()['id']}/cancelar"
    start = Barrier(2)

    def request(item):
        url, body = item
        with TestClient(app) as client:
            start.wait(timeout=10)
            kwargs = {} if body is None else {"json": body}
            return client.post(url, **kwargs).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(request, [(first_url, None), (second_url, second_body)]))
    if scenario in {"same_order", "complete_race"}:
        assert sorted(statuses) == [200, 409]
    else:
        assert statuses == [200, 200]
    with test_engine.connect() as connection:
        verify_test_connection(connection)
        state = connection.scalar(select(Pedido.estado).where(Pedido.id == order_id))
        completed_won = scenario == "complete_race" and statuses[1] == 200
        assert state == ("completado" if completed_won else "cancelado")
        expected = [4, 4] if completed_won else ([8, 5] if scenario == "replenishment" else [5, 5])
        assert [connection.scalar(select(Variante.stock).where(Variante.id == id)) for id in variants] == expected
