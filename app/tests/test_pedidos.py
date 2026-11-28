from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.modelos import Cliente, DetallePedido, Pedido, Producto, Variante
from app.services import pedidos as order_service


@pytest.fixture
def order_catalog(db_session):
    customer = Cliente(nombre="Pedido", email="pedido@example.com")
    first = Producto(nombre="CristianVarela", precio=Decimal("49.90"))
    second = Producto(nombre="WaveSound", precio=Decimal("69.90"))
    variants = [Variante(producto=first, talla="36", color="verde", stock=5),
                Variante(producto=second, talla="38", color="rojo", stock=3)]
    db_session.add_all([customer, *variants])
    db_session.commit()
    result = {"customer": customer.id, "variants": [v.id for v in variants], "products": [first.id, second.id]}
    db_session.expunge_all()
    return result


def payload(catalog):
    return {"cliente_id": catalog["customer"], "lineas": [
        {"variante_id": catalog["variants"][0], "cantidad": 2},
        {"variante_id": catalog["variants"][1], "cantidad": 1},
    ]}


def assert_no_order(db_session, catalog):
    db_session.expunge_all()
    assert db_session.scalar(select(func.count()).select_from(Pedido)) == 0
    assert db_session.scalar(select(func.count()).select_from(DetallePedido)) == 0
    assert [db_session.get(Variante, id).stock for id in catalog["variants"]] == [5, 3]


def test_create_order_snapshots_prices_and_calculates_total(staff_client, db_session, order_catalog):
    response = staff_client.post("/pedidos", json=payload(order_catalog))
    assert response.status_code == 201
    data = response.json()
    assert data["cliente_id"] == order_catalog["customer"]
    assert data["estado"] == "pendiente"
    assert data["fecha_creacion"]
    assert data["total"] == "169.70"
    assert [line["subtotal"] for line in data["detalles"]] == ["99.80", "69.90"]
    assert [line["precio_unitario"] for line in data["detalles"]] == ["49.90", "69.90"]
    assert all(line["pedido_id"] == data["id"] for line in data["detalles"])
    db_session.expunge_all()
    assert [db_session.get(Variante, id).stock for id in order_catalog["variants"]] == [3, 2]
    product = db_session.get(Producto, order_catalog["products"][0])
    product.precio = Decimal("100.00")
    db_session.commit()
    db_session.expunge_all()
    assert db_session.get(DetallePedido, data["detalles"][0]["id"]).precio_unitario == Decimal("49.90")


def test_duplicate_variants_grouped_before_discount(staff_client, db_session, order_catalog):
    variant_id = order_catalog["variants"][0]
    response = staff_client.post("/pedidos", json={"cliente_id": order_catalog["customer"], "lineas": [
        {"variante_id": variant_id, "cantidad": 2}, {"variante_id": variant_id, "cantidad": 3},
    ]})
    assert response.status_code == 201
    assert len(response.json()["detalles"]) == 1
    assert response.json()["detalles"][0]["cantidad"] == 5
    assert response.json()["total"] == "249.50"
    db_session.expunge_all()
    assert db_session.get(Variante, variant_id).stock == 0


@pytest.mark.parametrize("case", ["missing_customer", "inactive_customer", "missing_variant", "inactive_variant", "inactive_product", "insufficient", "grouped_insufficient", "grouped_overflow"])
def test_reject_entire_order(staff_client, db_session, order_catalog, case):
    body = payload(order_catalog)
    expected = 409
    if case == "missing_customer":
        body["cliente_id"] = 9223372036854775807
        expected = 404
    elif case == "inactive_customer":
        db_session.get(Cliente, order_catalog["customer"]).activo = False
    elif case == "missing_variant":
        body["lineas"][1]["variante_id"] = 9223372036854775807
        expected = 404
    elif case == "inactive_variant":
        db_session.get(Variante, order_catalog["variants"][1]).activo = False
    elif case == "inactive_product":
        db_session.get(Producto, order_catalog["products"][1]).activo = False
    elif case == "insufficient":
        body["lineas"][1]["cantidad"] = 4
    else:
        quantity = 3 if case == "grouped_insufficient" else 2147483647
        body["lineas"] = [{"variante_id": order_catalog["variants"][0], "cantidad": quantity}] * 2
    db_session.commit()
    response = staff_client.post("/pedidos", json=body)
    assert response.status_code == expected
    assert_no_order(db_session, order_catalog)


@pytest.mark.parametrize("change", [
    {"cliente_id": 0}, {"cliente_id": True}, {"cliente_id": "1"},
    {"cliente_id": 9223372036854775808}, {"lineas": []}, {"lineas": None},
    {"estado": "completado"}, {"total": "0.01"}, {"id": 99},
])
def test_invalid_order_body(staff_client, db_session, order_catalog, change):
    response = staff_client.post("/pedidos", json={**payload(order_catalog), **change})
    assert response.status_code == 422
    assert_no_order(db_session, order_catalog)


@pytest.mark.parametrize("change", [
    {"cantidad": 0}, {"cantidad": -1}, {"cantidad": True}, {"cantidad": "2"},
    {"cantidad": 1.5}, {"cantidad": None}, {"cantidad": 2147483648},
    {"variante_id": 0}, {"variante_id": True}, {"variante_id": "1"},
    {"variante_id": 9223372036854775808}, {"precio_unitario": "0.01"}, {"subtotal": "0.01"},
])
def test_invalid_order_line(staff_client, db_session, order_catalog, change):
    body = payload(order_catalog)
    body["lineas"][0].update(change)
    assert staff_client.post("/pedidos", json=body).status_code == 422
    assert_no_order(db_session, order_catalog)


@pytest.mark.parametrize("body", [{}, {"cliente_id": 1}, {"lineas": []}])
def test_missing_order_fields(staff_client, body):
    assert staff_client.post("/pedidos", json=body).status_code == 422


def test_maximum_input_lines(staff_client, order_catalog):
    body = payload(order_catalog)
    body["lineas"] = [body["lineas"][0]] * 1001
    assert staff_client.post("/pedidos", json=body).status_code == 422


def test_failure_after_flush_rolls_back_everything(staff_client, db_session, order_catalog, monkeypatch):
    def fail_commit():
        db_session.flush()
        raise RuntimeError("Fallo de prueba antes de confirmar")
    monkeypatch.setattr(db_session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Fallo de prueba"):
        staff_client.post("/pedidos", json=payload(order_catalog))
    assert_no_order(db_session, order_catalog)


def test_repeating_request_creates_another_order(staff_client, db_session, order_catalog):
    body = {"cliente_id": order_catalog["customer"], "lineas": [{"variante_id": order_catalog["variants"][0], "cantidad": 1}]}
    first = staff_client.post("/pedidos", json=body)
    second = staff_client.post("/pedidos", json=body)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    db_session.expunge_all()
    assert db_session.get(Variante, order_catalog["variants"][0]).stock == 3


def test_order_logs_only_success(staff_client, order_catalog, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(order_service, "logger", logger)
    body = payload(order_catalog)
    body["lineas"][1]["cantidad"] = 4
    assert staff_client.post("/pedidos", json=body).status_code == 409
    logger.info.assert_not_called()
    assert staff_client.post("/pedidos", json=payload(order_catalog)).status_code == 201
    logger.info.assert_called_once_with("Pedido registrado")


def test_order_documentation(staff_client):
    operation = staff_client.get("/openapi.json").json()["paths"]["/pedidos"]["post"]
    assert {"201", "404", "409", "422"}.issubset(operation["responses"])


@pytest.fixture
def stored_orders(staff_client, db_session, order_catalog):
    body = {"cliente_id": order_catalog["customer"], "lineas": [
        {"variante_id": order_catalog["variants"][0], "cantidad": 1},
        {"variante_id": order_catalog["variants"][1], "cantidad": 1},
    ]}
    saved = []
    for _ in range(3):
        response = staff_client.post("/pedidos", json=body)
        assert response.status_code == 201
        saved.append(response.json())
    db_session.expunge_all()
    return saved


def test_list_orders_empty(staff_client):
    response = staff_client.get("/pedidos")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_read_order_contains_customer_variants_and_historical_amounts(staff_client, stored_orders, order_catalog):
    original = stored_orders[0]
    response = staff_client.get(f"/pedidos/{original['id']}")
    assert response.status_code == 200
    data = response.json()
    assert {k: data[k] for k in ["id", "cliente_id", "fecha_creacion", "estado", "total"]} == {k: original[k] for k in ["id", "cliente_id", "fecha_creacion", "estado", "total"]}
    assert data["cliente"]["id"] == order_catalog["customer"]
    assert data["cliente"]["nombre"] == "Pedido"
    assert data["total"] == "119.80"
    assert [line["variante_id"] for line in data["detalles"]] == order_catalog["variants"]
    for line, original_line in zip(data["detalles"], original["detalles"]):
        assert {key: line[key] for key in original_line} == original_line
        assert line["variante"]["id"] == line["variante_id"]
        assert line["variante"]["sku"]
        assert line["variante"]["talla"]
        assert line["variante"]["color"]


def test_order_amounts_survive_price_change_and_inactive_records(staff_client, db_session, stored_orders, order_catalog):
    product = db_session.get(Producto, order_catalog["products"][0])
    product.precio = Decimal("99.99")
    product.activo = False
    db_session.get(Cliente, order_catalog["customer"]).activo = False
    db_session.get(Variante, order_catalog["variants"][0]).activo = False
    db_session.commit()
    db_session.expunge_all()
    response = staff_client.get(f"/pedidos/{stored_orders[0]['id']}")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == "119.80"
    assert data["detalles"][0]["precio_unitario"] == "49.90"
    assert data["detalles"][0]["subtotal"] == "49.90"
    assert data["detalles"][0]["variante"]["activo"] is False
    assert data["cliente"]["activo"] is False
    assert all(item["total"] == "119.80" for item in staff_client.get("/pedidos").json()["items"])


def test_orders_stable_pagination_with_equal_dates(staff_client, db_session, stored_orders):
    from datetime import datetime, timezone

    for original in stored_orders:
        db_session.get(Pedido, original["id"]).fecha_creacion = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.commit()
    db_session.expunge_all()
    first = staff_client.get("/pedidos", params={"limit": 2}).json()
    second = staff_client.get("/pedidos", params={"limit": 2, "offset": 2}).json()
    assert first["total"] == second["total"] == 3
    assert first["limit"] == second["limit"] == 2
    assert first["offset"] == 0 and second["offset"] == 2
    assert [item["id"] for item in first["items"] + second["items"]] == [o["id"] for o in reversed(stored_orders)]


def test_orders_sort_by_date_before_id(staff_client, db_session, stored_orders):
    from datetime import datetime, timezone

    db_session.get(Pedido, stored_orders[0]["id"]).fecha_creacion = datetime(2099, 1, 1, tzinfo=timezone.utc)
    db_session.commit()
    db_session.expunge_all()
    assert staff_client.get("/pedidos").json()["items"][0]["id"] == stored_orders[0]["id"]


@pytest.mark.parametrize("offset", [100, 9223372036854775807])
def test_empty_order_page_preserves_total(staff_client, stored_orders, offset):
    response = staff_client.get("/pedidos", params={"offset": offset})
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 3, "limit": 20, "offset": offset}


@pytest.mark.parametrize("query", ["limit=0", "limit=-1", "limit=101", "limit=abc", "offset=-1", "offset=abc", "offset=9223372036854775808"])
def test_order_pagination_invalid(staff_client, query):
    assert staff_client.get(f"/pedidos?{query}").status_code == 422


def test_missing_order_404(staff_client):
    response = staff_client.get("/pedidos/9223372036854775807")
    assert response.status_code == 404
    assert response.json() == {"detail": "El pedido no existe"}


@pytest.mark.parametrize("order_id", ["abc", "0", "-1", "9223372036854775808"])
def test_invalid_order_id(staff_client, order_id):
    assert staff_client.get(f"/pedidos/{order_id}").status_code == 422


def test_reads_preserve_stock_and_order_states(staff_client, db_session, stored_orders, order_catalog):
    for original, state in zip(stored_orders, ["pendiente", "completado", "cancelado"]):
        db_session.get(Pedido, original["id"]).estado = state
    db_session.commit()
    db_session.expunge_all()
    before = [db_session.get(Variante, id).stock for id in order_catalog["variants"]]
    listed = staff_client.get("/pedidos").json()
    assert {item["estado"] for item in listed["items"]} == {"pendiente", "completado", "cancelado"}
    for original in stored_orders:
        assert staff_client.get(f"/pedidos/{original['id']}").status_code == 200
    db_session.expunge_all()
    assert [db_session.get(Variante, id).stock for id in order_catalog["variants"]] == before
    assert db_session.scalar(select(func.count()).select_from(Pedido)) == 3
    assert db_session.scalar(select(func.count()).select_from(DetallePedido)) == 6


def test_list_orders_loads_related_records_in_batches(staff_client, db_session, stored_orders):
    from sqlalchemy import event

    selects = []
    connection = db_session.connection()
    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)
    event.listen(connection, "before_cursor_execute", record)
    try:
        response = staff_client.get("/pedidos")
    finally:
        event.remove(connection, "before_cursor_execute", record)
    assert response.status_code == 200
    assert len(response.json()["items"]) == 3
    # Incluye una consulta para autenticar al usuario.
    assert len(selects) <= 6


def test_order_reads_documented(staff_client):
    paths = staff_client.get("/openapi.json").json()["paths"]
    assert {p["name"] for p in paths["/pedidos"]["get"]["parameters"]} == {"limit", "offset", "cliente_id", "estado", "desde", "hasta"}
    assert {"200", "404", "422"}.issubset(paths["/pedidos/{pedido_id}"]["get"]["responses"])


def test_complete_order_preserves_all_other_data(staff_client, db_session, stored_orders, order_catalog):
    original = stored_orders[0]
    before = staff_client.get(f"/pedidos/{original['id']}").json()
    response = staff_client.post(f"/pedidos/{original['id']}/completar")
    assert response.status_code == 200
    assert response.json() == {**original, "estado": "completado"}
    db_session.expunge_all()
    assert staff_client.get(f"/pedidos/{original['id']}").json() == {**before, "estado": "completado"}
    assert db_session.get(Pedido, original["id"]).estado == "completado"
    assert all(db_session.get(Pedido, o["id"]).estado == "pendiente" for o in stored_orders[1:])
    assert db_session.scalar(select(func.count()).select_from(DetallePedido)) == 6


@pytest.mark.parametrize("state", ["completado", "cancelado"])
def test_complete_invalid_order_state_is_conflict(staff_client, db_session, stored_orders, state):
    original = stored_orders[0]
    db_session.get(Pedido, original["id"]).estado = state
    db_session.commit()
    db_session.expunge_all()
    before = staff_client.get(f"/pedidos/{original['id']}").json()
    response = staff_client.post(f"/pedidos/{original['id']}/completar")
    assert response.status_code == 409
    assert response.json() == {"detail": "Solo se pueden completar pedidos pendientes"}
    assert staff_client.get(f"/pedidos/{original['id']}").json() == before


def test_complete_repeated_request_conflicts_without_further_changes(staff_client, stored_orders, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(order_service, "logger", logger)
    url = f"/pedidos/{stored_orders[0]['id']}"
    assert staff_client.post(f"{url}/completar").status_code == 200
    before = staff_client.get(url).json()
    assert staff_client.post(f"{url}/completar").status_code == 409
    assert staff_client.get(url).json() == before
    logger.info.assert_called_once_with("Pedido completado")


def test_complete_does_not_require_active_customer_or_catalog(staff_client, db_session, stored_orders, order_catalog):
    db_session.get(Cliente, order_catalog["customer"]).activo = False
    for product_id in order_catalog["products"]:
        product = db_session.get(Producto, product_id)
        product.activo = False
        product.precio = Decimal("999.00")
    for variant_id in order_catalog["variants"]:
        variant = db_session.get(Variante, variant_id)
        variant.activo = False
        variant.stock = 0
    db_session.commit()
    db_session.expunge_all()
    response = staff_client.post(f"/pedidos/{stored_orders[0]['id']}/completar")
    assert response.status_code == 200
    assert response.json()["total"] == "119.80"
    db_session.expunge_all()
    assert [db_session.get(Variante, id).stock for id in order_catalog["variants"]] == [0, 0]


@pytest.mark.parametrize("order_id, expected", [("9223372036854775807", 404), ("abc", 422), ("0", 422), ("-1", 422), ("9223372036854775808", 422)])
def test_complete_missing_or_invalid_id(staff_client, order_id, expected):
    assert staff_client.post(f"/pedidos/{order_id}/completar").status_code == expected


def test_complete_failure_before_commit_rolls_back_state(staff_client, db_session, stored_orders, monkeypatch):
    original = stored_orders[0]
    before = staff_client.get(f"/pedidos/{original['id']}").json()
    def fail_commit():
        db_session.flush()
        raise RuntimeError("Fallo de prueba al completar")
    monkeypatch.setattr(db_session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Fallo de prueba"):
        staff_client.post(f"/pedidos/{original['id']}/completar")
    db_session.expunge_all()
    assert staff_client.get(f"/pedidos/{original['id']}").json() == before


def test_complete_refreshes_previously_loaded_state(staff_client, db_session, stored_orders):
    from sqlalchemy import update

    order = db_session.get(Pedido, stored_orders[0]["id"])
    assert order.estado == "pendiente"
    db_session.execute(update(Pedido).where(Pedido.id == order.id).values(estado="completado").execution_options(synchronize_session=False))
    db_session.commit()
    assert order.estado == "pendiente"
    assert staff_client.post(f"/pedidos/{order.id}/completar").status_code == 409


def test_complete_operation_documented(staff_client):
    operation = staff_client.get("/openapi.json").json()["paths"]["/pedidos/{pedido_id}/completar"]["post"]
    assert {"200", "404", "409", "422"}.issubset(operation["responses"])
    assert "requestBody" not in operation


def test_cancel_returns_each_line_and_preserves_history(staff_client, db_session, stored_orders, order_catalog):
    original = stored_orders[0]
    before = staff_client.get(f"/pedidos/{original['id']}").json()
    response = staff_client.post(f"/pedidos/{original['id']}/cancelar")
    assert response.status_code == 200
    assert response.json() == {**original, "estado": "cancelado"}
    db_session.expunge_all()
    after = staff_client.get(f"/pedidos/{original['id']}").json()
    assert {key: after[key] for key in ["id", "cliente_id", "fecha_creacion", "total", "cliente"]} == {key: before[key] for key in ["id", "cliente_id", "fecha_creacion", "total", "cliente"]}
    for old, new in zip(before["detalles"], after["detalles"]):
        assert {key: new[key] for key in original["detalles"][0]} == {key: old[key] for key in original["detalles"][0]}
        assert new["variante"]["stock"] == old["variante"]["stock"] + old["cantidad"]
    assert [db_session.get(Variante, id).stock for id in order_catalog["variants"]] == [3, 1]
    assert all(db_session.get(Pedido, o["id"]).estado == "pendiente" for o in stored_orders[1:])
    assert db_session.scalar(select(func.count()).select_from(DetallePedido)) == 6


def test_cancel_grouped_variant_returns_combined_quantity_once(staff_client, db_session, order_catalog):
    variant_id = order_catalog["variants"][0]
    response = staff_client.post("/pedidos", json={"cliente_id": order_catalog["customer"], "lineas": [{"variante_id": variant_id, "cantidad": 2}, {"variante_id": variant_id, "cantidad": 3}]})
    assert response.status_code == 201
    assert staff_client.post(f"/pedidos/{response.json()['id']}/cancelar").status_code == 200
    db_session.expunge_all()
    assert db_session.get(Variante, variant_id).stock == 5


@pytest.mark.parametrize("state", ["completado", "cancelado"])
def test_cancel_invalid_state_preserves_everything(staff_client, db_session, stored_orders, state):
    original = stored_orders[0]
    db_session.get(Pedido, original["id"]).estado = state
    db_session.commit()
    db_session.expunge_all()
    before = staff_client.get(f"/pedidos/{original['id']}").json()
    response = staff_client.post(f"/pedidos/{original['id']}/cancelar")
    assert response.status_code == 409
    assert response.json() == {"detail": "Solo se pueden cancelar pedidos pendientes"}
    assert staff_client.get(f"/pedidos/{original['id']}").json() == before


def test_cancel_repeat_does_not_return_stock_again(staff_client, stored_orders, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(order_service, "logger", logger)
    url = f"/pedidos/{stored_orders[0]['id']}"
    assert staff_client.post(f"{url}/cancelar").status_code == 200
    before = staff_client.get(url).json()
    assert staff_client.post(f"{url}/cancelar").status_code == 409
    assert staff_client.get(url).json() == before
    assert staff_client.post(f"{url}/completar").status_code == 409
    logger.info.assert_called_once_with("Pedido cancelado")


def test_cancel_inactive_catalog_and_customer_retains_historical_prices(staff_client, db_session, stored_orders, order_catalog):
    db_session.get(Cliente, order_catalog["customer"]).activo = False
    for id in order_catalog["products"]:
        product = db_session.get(Producto, id)
        product.activo = False
        product.precio = Decimal("999.00")
    for id in order_catalog["variants"]:
        db_session.get(Variante, id).activo = False
    db_session.commit()
    db_session.expunge_all()
    response = staff_client.post(f"/pedidos/{stored_orders[0]['id']}/cancelar")
    assert response.status_code == 200
    assert response.json()["total"] == "119.80"
    db_session.expunge_all()
    assert [db_session.get(Variante, id).stock for id in order_catalog["variants"]] == [3, 1]
    assert all(not db_session.get(Variante, id).activo for id in order_catalog["variants"])


def test_cancel_overflow_in_second_line_rejects_entire_return(staff_client, db_session, stored_orders, order_catalog):
    db_session.get(Variante, order_catalog["variants"][1]).stock = 2147483647
    db_session.commit()
    db_session.expunge_all()
    before = staff_client.get(f"/pedidos/{stored_orders[0]['id']}").json()
    assert staff_client.post(f"/pedidos/{stored_orders[0]['id']}/cancelar").status_code == 409
    assert staff_client.get(f"/pedidos/{stored_orders[0]['id']}").json() == before


def test_cancel_at_stock_upper_bound(staff_client, db_session, stored_orders, order_catalog):
    db_session.get(Variante, order_catalog["variants"][1]).stock = 2147483646
    db_session.commit()
    assert staff_client.post(f"/pedidos/{stored_orders[0]['id']}/cancelar").status_code == 200
    db_session.expunge_all()
    assert db_session.get(Variante, order_catalog["variants"][1]).stock == 2147483647


def test_cancel_failure_after_flush_rolls_back_state_and_stock(staff_client, db_session, stored_orders, monkeypatch):
    url = f"/pedidos/{stored_orders[0]['id']}"
    before = staff_client.get(url).json()
    def fail_commit():
        db_session.flush()
        raise RuntimeError("Fallo de prueba al cancelar")
    monkeypatch.setattr(db_session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Fallo de prueba"):
        staff_client.post(f"{url}/cancelar")
    db_session.expunge_all()
    assert staff_client.get(url).json() == before


@pytest.mark.parametrize("order_id, expected", [("9223372036854775807", 404), ("abc", 422), ("0", 422), ("-1", 422), ("9223372036854775808", 422)])
def test_cancel_invalid_or_missing_id(staff_client, order_id, expected):
    assert staff_client.post(f"/pedidos/{order_id}/cancelar").status_code == expected


def test_cancel_documented(staff_client):
    operation = staff_client.get("/openapi.json").json()["paths"]["/pedidos/{pedido_id}/cancelar"]["post"]
    assert {"200", "404", "409", "422"}.issubset(operation["responses"])
    assert "requestBody" not in operation


@pytest.fixture
def filter_orders(staff_client, db_session, stored_orders, order_catalog):
    from datetime import datetime, timezone

    customer = Cliente(nombre="Otro cliente", email="otro.filtros@example.com")
    db_session.add(customer)
    db_session.commit()
    created = staff_client.post("/pedidos", json={"cliente_id": customer.id, "lineas": [{"variante_id": order_catalog["variants"][0], "cantidad": 1}]})
    assert created.status_code == 201
    orders = stored_orders + [created.json()]
    for original, day, state in zip(orders, [1, 2, 3, 2], ["pendiente", "completado", "cancelado", "pendiente"]):
        order = db_session.get(Pedido, original["id"])
        order.fecha_creacion = datetime(2026, 11, day, 10, tzinfo=timezone.utc)
        order.estado = state
    db_session.commit()
    db_session.expunge_all()
    return {"orders": orders, "first_customer": order_catalog["customer"], "second_customer": customer.id}


@pytest.mark.parametrize("state, expected", [("pendiente", [3, 0]), ("completado", [1]), ("cancelado", [2])])
def test_filter_orders_by_state(staff_client, filter_orders, state, expected):
    response = staff_client.get("/pedidos", params={"estado": state})
    assert response.status_code == 200
    assert response.json()["total"] == len(expected)
    assert [item["id"] for item in response.json()["items"]] == [filter_orders["orders"][i]["id"] for i in expected]


@pytest.mark.parametrize("customer_key, expected", [("first_customer", [2, 1, 0]), ("second_customer", [3])])
def test_filter_orders_by_customer(staff_client, filter_orders, customer_key, expected):
    response = staff_client.get("/pedidos", params={"cliente_id": filter_orders[customer_key]})
    assert response.status_code == 200
    assert response.json()["total"] == len(expected)
    assert [item["id"] for item in response.json()["items"]] == [filter_orders["orders"][i]["id"] for i in expected]


@pytest.mark.parametrize("params, expected", [
    ({"desde": "2026-11-02T10:00:00Z"}, [2, 3, 1]),
    ({"hasta": "2026-11-02T10:00:00Z"}, [3, 1, 0]),
    ({"desde": "2026-11-02T10:00:00Z", "hasta": "2026-11-02T10:00:00Z"}, [3, 1]),
    ({"desde": "2026-11-02T12:00:00+02:00", "hasta": "2026-11-02T05:00:00-05:00"}, [3, 1]),
    ({"desde": "2026-11-02T10:00:00.000001Z", "hasta": "2026-11-03T09:59:59.999999Z"}, []),
])
def test_order_date_range_boundaries_and_timezones(staff_client, filter_orders, params, expected):
    response = staff_client.get("/pedidos", params=params)
    assert response.status_code == 200
    assert response.json()["total"] == len(expected)
    assert [item["id"] for item in response.json()["items"]] == [filter_orders["orders"][i]["id"] for i in expected]


def test_all_order_filters_combine_before_pagination(staff_client, filter_orders):
    params = {"cliente_id": filter_orders["first_customer"], "estado": "pendiente", "desde": "2026-11-01T00:00:00Z", "hasta": "2026-11-02T23:59:59Z", "limit": 1}
    response = staff_client.get("/pedidos", params=params)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [filter_orders["orders"][0]["id"]]
    assert response.json()["total"] == 1
    params["offset"] = 1
    assert staff_client.get("/pedidos", params=params).json() == {"items": [], "total": 1, "limit": 1, "offset": 1}


def test_filtered_order_pages_stable_with_matching_total(staff_client, filter_orders):
    first = staff_client.get("/pedidos", params={"estado": "pendiente", "limit": 1}).json()
    second = staff_client.get("/pedidos", params={"estado": "pendiente", "limit": 1, "offset": 1}).json()
    assert first["total"] == second["total"] == 2
    assert [first["items"][0]["id"], second["items"][0]["id"]] == [filter_orders["orders"][i]["id"] for i in [3, 0]]


@pytest.mark.parametrize("params", [
    {"cliente_id": 9223372036854775807},
    {"estado": "completado", "desde": "2099-01-01T00:00:00Z"},
])
def test_no_matching_orders_returns_empty_page(staff_client, filter_orders, params):
    response = staff_client.get("/pedidos", params=params)
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


@pytest.mark.parametrize("params", [
    {"cliente_id": 0}, {"cliente_id": -1}, {"cliente_id": "abc"},
    {"cliente_id": 9223372036854775808}, {"estado": "otro"}, {"estado": "Pendiente"},
    {"desde": "ayer"}, {"hasta": "2026-02-30T00:00:00Z"},
    {"desde": "2026-11-01T00:00:00"}, {"hasta": "2026-11-01"},
    {"desde": "2026-11-02T00:00:00Z", "hasta": "2026-11-01T00:00:00Z"},
    {"desde": "2026-11-02T10:00:00-05:00", "hasta": "2026-11-02T12:00:00+02:00"},
])
def test_invalid_order_filters_return_422(staff_client, params):
    response = staff_client.get("/pedidos", params=params)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_filtered_reads_preserve_data_and_allow_inactive_customer(staff_client, db_session, filter_orders):
    customer = db_session.get(Cliente, filter_orders["first_customer"])
    customer.activo = False
    db_session.commit()
    db_session.expunge_all()
    before = staff_client.get("/pedidos").json()
    params = {"cliente_id": filter_orders["first_customer"], "estado": "cancelado"}
    response = staff_client.get("/pedidos", params=params)
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["cliente"]["activo"] is False
    db_session.expunge_all()
    assert staff_client.get("/pedidos").json() == before


def csv_rows(response):
    import csv
    import io
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"), newline="")))


def test_csv_empty_headers_encoding_and_http(staff_client):
    response = staff_client.get("/pedidos/exportar.csv")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="pedidos.csv"'
    assert response.headers["cache-control"] == "no-store"
    assert response.content == b'\xef\xbb\xbfid,fecha_creacion,cliente_id,cliente_nombre,estado,total\r\n'
    assert csv_rows(response) == []


def test_csv_one_row_per_order_and_historical_totals(staff_client, db_session, stored_orders, order_catalog):
    db_session.get(Producto, order_catalog["products"][0]).precio = Decimal("999.00")
    db_session.commit()
    response = staff_client.get("/pedidos/exportar.csv")
    assert response.status_code == 200
    rows = csv_rows(response)
    assert len(rows) == 3
    assert [int(row["id"]) for row in rows] == [o["id"] for o in reversed(stored_orders)]
    assert all(row["total"] == "119.80" for row in rows)
    assert all(row["cliente_nombre"] == "Pedido" for row in rows)
    assert all(row["cliente_id"] == str(order_catalog["customer"]) for row in rows)
    assert all(row["fecha_creacion"] and row["estado"] == "pendiente" for row in rows)


@pytest.mark.parametrize("name", ['María, "López"', "José\nGarcía", "Ángela\r\nMuñoz", "Peña e hijos"])
def test_csv_escapes_special_characters_and_accents(staff_client, db_session, stored_orders, order_catalog, name):
    db_session.get(Cliente, order_catalog["customer"]).nombre = name
    db_session.commit()
    rows = csv_rows(staff_client.get("/pedidos/exportar.csv"))
    assert len(rows) == 3
    assert all(row["cliente_nombre"] == name for row in rows)
    assert all(set(row) == {"id", "fecha_creacion", "cliente_id", "cliente_nombre", "estado", "total"} for row in rows)


@pytest.mark.parametrize("name", ['=HYPERLINK("https://example.com")', "+SUM(1,2)", "-1+2", "@SUM(1,2)", "  =1+1", "\tNombre", "\rNombre", "\nNombre", " \t@formula"])
def test_csv_neutralizes_spreadsheet_formulas(staff_client, db_session, stored_orders, order_catalog, name):
    db_session.get(Cliente, order_catalog["customer"]).nombre = name
    db_session.commit()
    rows = csv_rows(staff_client.get("/pedidos/exportar.csv"))
    assert all(row["cliente_nombre"] == "'" + name for row in rows)
    db_session.expunge_all()
    assert db_session.get(Cliente, order_catalog["customer"]).nombre == name


@pytest.mark.parametrize("params", [
    {"estado": "pendiente"}, {"estado": "cancelado"},
    {"desde": "2026-11-02T10:00:00Z"},
    {"hasta": "2026-11-02T10:00:00Z"},
    {"desde": "2026-11-02T12:00:00+02:00", "hasta": "2026-11-02T05:00:00-05:00"},
    {"estado": "pendiente", "desde": "2026-11-02T00:00:00Z", "hasta": "2026-11-03T23:59:59Z"},
    {"cliente_id": 9223372036854775807},
])
def test_csv_matches_filtered_list(staff_client, filter_orders, params):
    params = {"cliente_id": filter_orders["first_customer"], **params}
    expected = staff_client.get("/pedidos", params=params).json()["items"]
    response = staff_client.get("/pedidos/exportar.csv", params=params)
    assert response.status_code == 200
    rows = csv_rows(response)
    assert [int(row["id"]) for row in rows] == [order["id"] for order in expected]
    assert [row["total"] for row in rows] == [order["total"] for order in expected]


@pytest.mark.parametrize("params", [
    {"cliente_id": 0}, {"cliente_id": 9223372036854775808}, {"estado": "otro"},
    {"desde": "ayer"}, {"hasta": "2026-02-30T00:00:00Z"},
    {"desde": "2026-11-01T00:00:00"},
    {"desde": "2026-11-02T00:00:00Z", "hasta": "2026-11-01T00:00:00Z"},
])
def test_csv_invalid_filters_rejected(staff_client, params):
    response = staff_client.get("/pedidos/exportar.csv", params=params)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_csv_exports_all_matches_beyond_page_size(staff_client, db_session, order_catalog):
    for _ in range(25):
        order = Pedido(cliente_id=order_catalog["customer"])
        order.detalles = [DetallePedido(variante_id=order_catalog["variants"][0], cantidad=1, precio_unitario=Decimal("49.90"))]
        db_session.add(order)
    db_session.commit()
    db_session.expunge_all()
    page = staff_client.get("/pedidos").json()
    assert len(page["items"]) == 20 and page["total"] == 25
    rows = csv_rows(staff_client.get("/pedidos/exportar.csv"))
    assert len(rows) == 25
    assert len({row["id"] for row in rows}) == 25
    assert all(row["total"] == "49.90" for row in rows)


def test_csv_preserves_orders_and_stock_with_inactive_customer(staff_client, db_session, filter_orders):
    db_session.get(Cliente, filter_orders["first_customer"]).activo = False
    db_session.commit()
    db_session.expunge_all()
    before = staff_client.get("/pedidos").json()
    response = staff_client.get("/pedidos/exportar.csv")
    assert response.status_code == 200
    assert len(csv_rows(response)) == 4
    db_session.expunge_all()
    assert staff_client.get("/pedidos").json() == before


def test_csv_is_a_single_aggregate_query(staff_client, db_session, stored_orders):
    from sqlalchemy import event
    selects = []
    connection = db_session.connection()
    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)
    event.listen(connection, "before_cursor_execute", record)
    try:
        response = staff_client.get("/pedidos/exportar.csv")
    finally:
        event.remove(connection, "before_cursor_execute", record)
    assert response.status_code == 200
    # Una consulta de autenticación y otra para exportar todos los pedidos.
    assert len(selects) == 2


def test_csv_documented_as_download_with_filters(staff_client):
    operation = staff_client.get("/openapi.json").json()["paths"]["/pedidos/exportar.csv"]["get"]
    assert "text/csv" in operation["responses"]["200"]["content"]
    assert {p["name"] for p in operation["parameters"]} == {"cliente_id", "estado", "desde", "hasta"}
