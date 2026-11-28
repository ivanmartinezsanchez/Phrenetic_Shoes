from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.modelos import Cliente, DetallePedido, Pedido, Producto, Variante
from app.services import pedidos as order_service


@pytest.fixture
def order_catalog(db_session):
    customer = Cliente(nombre="Pedido", email="pedido@example.com")
    first = Producto(nombre="Varela", precio=Decimal("49.90"))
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


def test_create_order_snapshots_prices_and_calculates_total(client, db_session, order_catalog):
    response = client.post("/pedidos", json=payload(order_catalog))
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


def test_duplicate_variants_grouped_before_discount(client, db_session, order_catalog):
    variant_id = order_catalog["variants"][0]
    response = client.post("/pedidos", json={"cliente_id": order_catalog["customer"], "lineas": [
        {"variante_id": variant_id, "cantidad": 2}, {"variante_id": variant_id, "cantidad": 3},
    ]})
    assert response.status_code == 201
    assert len(response.json()["detalles"]) == 1
    assert response.json()["detalles"][0]["cantidad"] == 5
    assert response.json()["total"] == "249.50"
    db_session.expunge_all()
    assert db_session.get(Variante, variant_id).stock == 0


@pytest.mark.parametrize("case", ["missing_customer", "inactive_customer", "missing_variant", "inactive_variant", "inactive_product", "insufficient", "grouped_insufficient", "grouped_overflow"])
def test_reject_entire_order(client, db_session, order_catalog, case):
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
    response = client.post("/pedidos", json=body)
    assert response.status_code == expected
    assert_no_order(db_session, order_catalog)


@pytest.mark.parametrize("change", [
    {"cliente_id": 0}, {"cliente_id": True}, {"cliente_id": "1"},
    {"cliente_id": 9223372036854775808}, {"lineas": []}, {"lineas": None},
    {"estado": "completado"}, {"total": "0.01"}, {"id": 99},
])
def test_invalid_order_body(client, db_session, order_catalog, change):
    response = client.post("/pedidos", json={**payload(order_catalog), **change})
    assert response.status_code == 422
    assert_no_order(db_session, order_catalog)


@pytest.mark.parametrize("change", [
    {"cantidad": 0}, {"cantidad": -1}, {"cantidad": True}, {"cantidad": "2"},
    {"cantidad": 1.5}, {"cantidad": None}, {"cantidad": 2147483648},
    {"variante_id": 0}, {"variante_id": True}, {"variante_id": "1"},
    {"variante_id": 9223372036854775808}, {"precio_unitario": "0.01"}, {"subtotal": "0.01"},
])
def test_invalid_order_line(client, db_session, order_catalog, change):
    body = payload(order_catalog)
    body["lineas"][0].update(change)
    assert client.post("/pedidos", json=body).status_code == 422
    assert_no_order(db_session, order_catalog)


@pytest.mark.parametrize("body", [{}, {"cliente_id": 1}, {"lineas": []}])
def test_missing_order_fields(client, body):
    assert client.post("/pedidos", json=body).status_code == 422


def test_maximum_input_lines(client, order_catalog):
    body = payload(order_catalog)
    body["lineas"] = [body["lineas"][0]] * 1001
    assert client.post("/pedidos", json=body).status_code == 422


def test_failure_after_flush_rolls_back_everything(client, db_session, order_catalog, monkeypatch):
    def fail_commit():
        db_session.flush()
        raise RuntimeError("Fallo de prueba antes de confirmar")
    monkeypatch.setattr(db_session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="Fallo de prueba"):
        client.post("/pedidos", json=payload(order_catalog))
    assert_no_order(db_session, order_catalog)


def test_repeating_request_creates_another_order(client, db_session, order_catalog):
    body = {"cliente_id": order_catalog["customer"], "lineas": [{"variante_id": order_catalog["variants"][0], "cantidad": 1}]}
    first = client.post("/pedidos", json=body)
    second = client.post("/pedidos", json=body)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    db_session.expunge_all()
    assert db_session.get(Variante, order_catalog["variants"][0]).stock == 3


def test_order_logs_only_success(client, order_catalog, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(order_service, "logger", logger)
    body = payload(order_catalog)
    body["lineas"][1]["cantidad"] = 4
    assert client.post("/pedidos", json=body).status_code == 409
    logger.info.assert_not_called()
    assert client.post("/pedidos", json=payload(order_catalog)).status_code == 201
    logger.info.assert_called_once_with("Pedido registrado")


def test_order_documentation(client):
    operation = client.get("/openapi.json").json()["paths"]["/pedidos"]["post"]
    assert {"201", "404", "409", "422"}.issubset(operation["responses"])
