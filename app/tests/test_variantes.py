from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import event, func, select

from app.modelos import Producto, Variante
from app.services import variantes as variant_service


@pytest.fixture
def variant_product(db_session):
    product = Producto(nombre="CristianVarela", precio=Decimal("49.90"))
    db_session.add(product)
    db_session.commit()
    return product.id


@pytest.mark.parametrize("name, code", [
    ("CristianVarela", "VAR"), ("WaveSound", "WAVE"), ("MonicaOsmo", "MON"),
])
@pytest.mark.parametrize("size", ["36", "37", "38", "39", "40"])
@pytest.mark.parametrize("color, suffix", [("verde", "VER"), ("amarillo", "AMA"), ("rojo", "ROJ")])
def test_create_all_catalog_combinations(staff_client, db_session, name, code, size, color, suffix):
    product = Producto(nombre=name, precio=Decimal("49.90"))
    db_session.add(product)
    db_session.commit()
    response = staff_client.post("/variantes", json={
        "producto_id": product.id, "talla": size, "color": color, "stock": 5,
    })
    assert response.status_code == 201
    data = response.json()
    assert data == {
        "id": data["id"], "producto_id": product.id,
        "sku": f"{code}-{size}-{suffix}", "talla": size,
        "color": color, "stock": 5, "activo": True,
    }
    db_session.expunge_all()
    saved = db_session.get(Variante, data["id"])
    assert saved.sku == data["sku"]
    assert saved.stock == 5
    catalog = staff_client.get(f"/productos/{product.id}").json()
    assert catalog["precio"] == "49.90"
    assert catalog["variantes"] == [data]


@pytest.mark.parametrize("stock, expected", [(None, 0), (0, 0), (2147483647, 2147483647)])
def test_initial_stock_default_and_bounds(staff_client, variant_product, stock, expected):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde"}
    if stock is not None:
        payload["stock"] = stock
    response = staff_client.post("/variantes", json=payload)
    assert response.status_code == 201
    assert response.json()["stock"] == expected


@pytest.mark.parametrize("changes", [
    {"producto_id": 0}, {"producto_id": -1}, {"producto_id": True},
    {"producto_id": "1"}, {"producto_id": 1.5}, {"producto_id": None},
    {"producto_id": 9223372036854775808},
    {"talla": "35"}, {"talla": "41"}, {"talla": "36.5"}, {"talla": 36},
    {"talla": None}, {"color": "azul"}, {"color": "Verde"}, {"color": None},
    {"stock": -1}, {"stock": True}, {"stock": 1.5}, {"stock": "5"},
    {"stock": None}, {"stock": 2147483648},
    {"sku": "MANUAL-36-VER"}, {"activo": False}, {"id": 1}, {"precio": "5.00"},
])
def test_invalid_variant_does_not_insert(staff_client, db_session, variant_product, changes):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde", **changes}
    response = staff_client.post("/variantes", json=payload)
    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 0


@pytest.mark.parametrize("missing", ["producto_id", "talla", "color"])
def test_variant_required_fields(staff_client, variant_product, missing):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde"}
    del payload[missing]
    assert staff_client.post("/variantes", json=payload).status_code == 422


def test_variant_missing_product_is_404(staff_client, db_session):
    response = staff_client.post("/variantes", json={
        "producto_id": 9223372036854775807, "talla": "36", "color": "verde",
    })
    assert response.status_code == 404
    assert response.json() == {"detail": "El modelo de calzado no existe"}
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 0


@pytest.mark.parametrize("name, active", [("CristianVarela", False), ("Nuevo modelo", True)])
def test_variant_rejects_inactive_or_uncoded_product(staff_client, db_session, name, active):
    product = Producto(nombre=name, precio=Decimal("49.90"), activo=active)
    db_session.add(product)
    db_session.commit()
    response = staff_client.post("/variantes", json={"producto_id": product.id, "talla": "36", "color": "verde"})
    assert response.status_code == 409
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 0


@pytest.mark.parametrize("duplicate_model", [False, True])
def test_duplicate_variant_or_global_sku_rolls_back_and_session_recovers(staff_client, db_session, variant_product, duplicate_model):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde", "stock": 4}
    first = staff_client.post("/variantes", json=payload)
    assert first.status_code == 201
    if duplicate_model:
        second_product = Producto(nombre="CristianVarela", precio=Decimal("59.90"))
        db_session.add(second_product)
        db_session.commit()
        payload["producto_id"] = second_product.id
    conflict = staff_client.post("/variantes", json={**payload, "stock": 99})
    assert conflict.status_code == 409
    db_session.expunge_all()
    saved = db_session.get(Variante, first.json()["id"])
    assert saved.stock == 4
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 1
    recovered = staff_client.post("/variantes", json={**payload, "talla": "37"})
    assert recovered.status_code == 201
    assert recovered.json()["sku"] == "VAR-37-VER"


def test_inactive_variant_still_reserves_combination(staff_client, db_session, variant_product):
    saved = Variante(producto_id=variant_product, talla="36", color="verde", stock=0, activo=False)
    db_session.add(saved)
    db_session.commit()
    response = staff_client.post("/variantes", json={"producto_id": variant_product, "talla": "36", "color": "verde"})
    assert response.status_code == 409


def test_sku_is_omitted_from_insert_and_generated_by_database(staff_client, db_session, variant_product):
    inserts = []
    def record(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO variantes"):
            inserts.append(statement)
    connection = db_session.connection()
    event.listen(connection, "before_cursor_execute", record)
    try:
        response = staff_client.post("/variantes", json={"producto_id": variant_product, "talla": "38", "color": "rojo"})
    finally:
        event.remove(connection, "before_cursor_execute", record)
    assert response.status_code == 201
    assert len(inserts) == 1
    columns = inserts[0].split("VALUES", 1)[0]
    assert "sku" not in columns
    assert response.json()["sku"] == "VAR-38-ROJ"


def test_variant_creation_prevents_later_product_rename(staff_client, variant_product):
    assert staff_client.post("/variantes", json={"producto_id": variant_product, "talla": "36", "color": "verde"}).status_code == 201
    assert staff_client.put(f"/productos/{variant_product}", json={"nombre": "WaveSound", "precio": "49.90"}).status_code == 409


def test_sku_name_normalization_matches_trigger(staff_client, db_session):
    product = Producto(nombre="  wAvEsOuNd  ", precio=Decimal("69.90"))
    db_session.add(product)
    db_session.commit()
    response = staff_client.post("/variantes", json={"producto_id": product.id, "talla": "40", "color": "amarillo"})
    assert response.status_code == 201
    assert response.json()["sku"] == "WAVE-40-AMA"


def test_variant_logs_only_static_event(staff_client, variant_product, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(variant_service, "logger", logger)
    assert staff_client.post("/variantes", json={"producto_id": variant_product, "talla": "36", "color": "verde"}).status_code == 201
    logger.info.assert_called_once_with("Variante registrada")


def test_variant_creation_documented(staff_client):
    specification = staff_client.get("/openapi.json").json()
    operation = specification["paths"]["/variantes"]["post"]
    assert {"201", "404", "409", "422"}.issubset(operation["responses"])
    schema = specification["components"]["schemas"]["VarianteCreate"]
    assert set(schema["required"]) == {"producto_id", "talla", "color"}
    assert set(schema["properties"]) == {"producto_id", "talla", "color", "stock"}
    assert schema["additionalProperties"] is False


@pytest.fixture
def stored_variant(db_session, variant_product):
    variant = Variante(producto_id=variant_product, talla="38", color="rojo", stock=5)
    db_session.add(variant)
    db_session.commit()
    expected = {
        "id": variant.id, "producto_id": variant_product, "sku": "VAR-38-ROJ",
        "talla": "38", "color": "rojo", "stock": 5, "activo": True,
    }
    db_session.expunge_all()
    return expected


@pytest.mark.parametrize("inactive_variant, inactive_product", [(False, False), (True, False), (False, True), (True, True)])
def test_read_variant_by_id_and_sku_including_inactive(staff_client, db_session, stored_variant, inactive_variant, inactive_product):
    original = stored_variant
    variant = db_session.get(Variante, original["id"])
    product = db_session.get(Producto, original["producto_id"])
    variant.activo = not inactive_variant
    product.activo = not inactive_product
    db_session.commit()
    db_session.expunge_all()
    expected = {**original, "activo": not inactive_variant}
    by_id = staff_client.get(f"/variantes/{original['id']}")
    by_sku = staff_client.get(f"/variantes/sku/{original['sku']}")
    assert by_id.status_code == by_sku.status_code == 200
    assert by_id.json() == by_sku.json() == expected
    db_session.expunge_all()
    assert db_session.get(Variante, original["id"]).stock == 5
    assert db_session.get(Producto, original["producto_id"]).activo == (not inactive_product)


@pytest.mark.parametrize("url", ["/variantes/9223372036854775807", "/variantes/sku/VAR-40-ROJ", "/variantes/sku/var-38-roj", "/variantes/sku/desconocido"])
def test_read_variant_missing_returns_404(staff_client, stored_variant, url):
    response = staff_client.get(url)
    assert response.status_code == 404
    assert response.json() == {"detail": "La variante no existe"}


@pytest.mark.parametrize("method", ["get", "delete"])
@pytest.mark.parametrize("variant_id", ["abc", "0", "-1", "9223372036854775808"])
def test_variant_invalid_id(staff_client, method, variant_id):
    assert getattr(staff_client, method)(f"/variantes/{variant_id}").status_code == 422


@pytest.mark.parametrize("sku", ["X" * 65, "VAR%0038"])
def test_invalid_sku_path(staff_client, sku):
    assert staff_client.get(f"/variantes/sku/{sku}").status_code == 422


def test_deactivate_missing_variant_returns_404(staff_client):
    response = staff_client.delete("/variantes/9223372036854775807")
    assert response.status_code == 404
    assert response.json() == {"detail": "La variante no existe"}


def test_variant_deactivation_is_idempotent_and_keeps_identity(staff_client, db_session, stored_variant, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(variant_service, "logger", logger)
    original = stored_variant
    first = staff_client.delete(f"/variantes/{original['id']}")
    repeated = staff_client.delete(f"/variantes/{original['id']}")
    expected = {**original, "activo": False}
    assert first.status_code == repeated.status_code == 200
    assert first.json() == repeated.json() == expected
    assert staff_client.get(f"/variantes/{original['id']}").json() == expected
    assert staff_client.get(f"/variantes/sku/{original['sku']}").json() == expected
    db_session.expunge_all()
    saved = db_session.get(Variante, original["id"])
    assert saved.stock == 5
    assert saved.activo is False
    assert db_session.get(Producto, original["producto_id"]).activo is True
    logger.info.assert_called_once_with("Variante desactivada")


def test_variant_deactivation_preserves_sales_and_other_variants(staff_client, db_session, stored_variant):
    from app.modelos import Cliente, Pedido, DetallePedido

    original = stored_variant
    other = Variante(producto_id=original["producto_id"], talla="39", color="verde", stock=7)
    customer = Cliente(nombre="Historial", email="historial.variante@example.com")
    order = Pedido(cliente=customer, estado="completado")
    detail = DetallePedido(pedido=order, variante_id=original["id"], cantidad=2, precio_unitario=Decimal("39.90"))
    db_session.add_all([other, detail])
    db_session.commit()
    other_id, order_id, detail_id, customer_id = other.id, order.id, detail.id, customer.id
    db_session.expunge_all()

    assert staff_client.delete(f"/variantes/{original['id']}").status_code == 200
    db_session.expunge_all()
    saved = db_session.get(DetallePedido, detail_id)
    assert saved.variante_id == original["id"]
    assert saved.pedido_id == order_id
    assert saved.cantidad == 2
    assert saved.precio_unitario == Decimal("39.90")
    assert db_session.get(Pedido, order_id).estado == "completado"
    assert db_session.get(Pedido, order_id).cliente_id == customer_id
    assert db_session.get(Variante, original["id"]).stock == original["stock"]
    assert db_session.get(Variante, other_id).activo is True
    assert db_session.get(Variante, other_id).stock == 7


def test_deactivation_changes_catalog_availability_and_reserves_sku(staff_client, stored_variant):
    original = stored_variant
    params = {"modelo": "CristianVarela", "disponible": True}
    assert staff_client.get("/productos", params=params).json()["total"] == 1
    assert staff_client.delete(f"/variantes/{original['id']}").status_code == 200
    assert staff_client.get("/productos", params=params).json()["total"] == 0
    unavailable = staff_client.get("/productos", params={"modelo": "CristianVarela", "disponible": False}).json()
    assert unavailable["items"][0]["variantes"] == [{**original, "activo": False}]
    assert staff_client.post("/variantes", json={"producto_id": original["producto_id"], "talla": "38", "color": "rojo"}).status_code == 409


def test_deactivate_variant_of_inactive_model(staff_client, stored_variant):
    assert staff_client.delete(f"/productos/{stored_variant['producto_id']}").status_code == 200
    response = staff_client.delete(f"/variantes/{stored_variant['id']}")
    assert response.status_code == 200
    assert response.json() == {**stored_variant, "activo": False}


@pytest.mark.parametrize("method", ["put", "patch"])
def test_variant_identity_has_no_edit_endpoint(staff_client, stored_variant, method):
    response = getattr(staff_client, method)(f"/variantes/{stored_variant['id']}", json={"sku": "OTRO", "talla": "40"})
    assert response.status_code == 405
    assert staff_client.get(f"/variantes/{stored_variant['id']}").json() == stored_variant


def test_variant_reads_and_deactivation_documented(staff_client):
    paths = staff_client.get("/openapi.json").json()["paths"]
    for operation in [paths["/variantes/{variante_id}"]["get"], paths["/variantes/{variante_id}"]["delete"], paths["/variantes/sku/{sku}"]["get"]]:
        assert {"200", "404", "422"}.issubset(operation["responses"])


@pytest.mark.parametrize("operation, quantity, expected", [
    ("reposiciones", 3, 8), ("ajustes", 3, 8), ("ajustes", -2, 3), ("ajustes", -5, 0),
])
def test_stock_changes_are_deltas(staff_client, db_session, stored_variant, operation, quantity, expected):
    original = stored_variant
    response = staff_client.post(f"/variantes/{original['id']}/{operation}", json={"cantidad": quantity})
    assert response.status_code == 200
    assert response.json() == {**original, "stock": expected}
    db_session.expunge_all()
    assert db_session.get(Variante, original["id"]).stock == expected
    assert staff_client.get(f"/variantes/sku/{original['sku']}").json()["stock"] == expected


@pytest.mark.parametrize("operation", ["reposiciones", "ajustes"])
@pytest.mark.parametrize("quantity", [0, True, False, "2", 1.0, 1.5, None, 2147483648, -2147483648])
def test_invalid_stock_input_preserves_record(staff_client, stored_variant, operation, quantity):
    original = stored_variant
    response = staff_client.post(f"/variantes/{original['id']}/{operation}", json={"cantidad": quantity})
    assert response.status_code == 422
    assert staff_client.get(f"/variantes/{original['id']}").json() == original


def test_negative_replenishment_is_invalid(staff_client, stored_variant):
    response = staff_client.post(f"/variantes/{stored_variant['id']}/reposiciones", json={"cantidad": -1})
    assert response.status_code == 422


@pytest.mark.parametrize("operation", ["reposiciones", "ajustes"])
@pytest.mark.parametrize("payload", [{}, {"cantidad": 1, "stock": 99}, {"cantidad": 1, "activo": True}])
def test_stock_requires_quantity_and_rejects_extra_fields(staff_client, stored_variant, operation, payload):
    assert staff_client.post(f"/variantes/{stored_variant['id']}/{operation}", json=payload).status_code == 422


@pytest.mark.parametrize("operation, quantity", [("ajustes", -6), ("ajustes", 2147483647), ("reposiciones", 2147483647)])
def test_stock_out_of_range_conflict_rolls_back_and_recovers(staff_client, stored_variant, operation, quantity):
    original = stored_variant
    response = staff_client.post(f"/variantes/{original['id']}/{operation}", json={"cantidad": quantity})
    assert response.status_code == 409
    assert staff_client.get(f"/variantes/{original['id']}").json() == original
    recovered = staff_client.post(f"/variantes/{original['id']}/ajustes", json={"cantidad": -1})
    assert recovered.status_code == 200
    assert recovered.json()["stock"] == 4


def test_stock_upper_bound_and_zero(staff_client, db_session, stored_variant):
    variant = db_session.get(Variante, stored_variant["id"])
    variant.stock = 0
    db_session.commit()
    url = f"/variantes/{variant.id}"
    maximum = staff_client.post(f"{url}/reposiciones", json={"cantidad": 2147483647})
    assert maximum.status_code == 200
    assert maximum.json()["stock"] == 2147483647
    empty = staff_client.post(f"{url}/ajustes", json={"cantidad": -2147483647})
    assert empty.status_code == 200
    assert empty.json()["stock"] == 0


@pytest.mark.parametrize("operation", ["reposiciones", "ajustes"])
def test_repeated_stock_request_applies_each_time(staff_client, stored_variant, operation):
    url = f"/variantes/{stored_variant['id']}/{operation}"
    first = staff_client.post(url, json={"cantidad": 2})
    repeated = staff_client.post(url, json={"cantidad": 2})
    assert first.json()["stock"] == 7
    assert repeated.json()["stock"] == 9


@pytest.mark.parametrize("operation", ["reposiciones", "ajustes"])
@pytest.mark.parametrize("variant_id, expected", [("9223372036854775807", 404), ("abc", 422), ("0", 422), ("-1", 422), ("9223372036854775808", 422)])
def test_stock_missing_or_invalid_id(staff_client, operation, variant_id, expected):
    assert staff_client.post(f"/variantes/{variant_id}/{operation}", json={"cantidad": 1}).status_code == expected


def test_stock_can_correct_inactive_variant_and_model_without_reactivation(staff_client, stored_variant):
    original = stored_variant
    assert staff_client.delete(f"/variantes/{original['id']}").status_code == 200
    assert staff_client.delete(f"/productos/{original['producto_id']}").status_code == 200
    response = staff_client.post(f"/variantes/{original['id']}/reposiciones", json={"cantidad": 2})
    assert response.status_code == 200
    assert response.json() == {**original, "stock": 7, "activo": False}
    assert staff_client.get(f"/productos/{original['producto_id']}").json()["activo"] is False


def test_stock_operations_preserve_sales_and_identity(staff_client, db_session, stored_variant):
    from app.modelos import Cliente, Pedido, DetallePedido

    original = stored_variant
    customer = Cliente(nombre="Inventario", email="inventario@example.com")
    order = Pedido(cliente=customer, estado="completado")
    detail = DetallePedido(pedido=order, variante_id=original["id"], cantidad=2, precio_unitario=Decimal("39.90"))
    other = Variante(producto_id=original["producto_id"], talla="39", color="verde", stock=7)
    db_session.add_all([detail, other])
    db_session.commit()
    detail_id, order_id, other_id = detail.id, order.id, other.id
    assert staff_client.post(f"/variantes/{original['id']}/reposiciones", json={"cantidad": 3}).status_code == 200
    assert staff_client.post(f"/variantes/{original['id']}/ajustes", json={"cantidad": -2}).status_code == 200
    db_session.expunge_all()
    assert staff_client.get(f"/variantes/{original['id']}").json() == {**original, "stock": 6}
    saved = db_session.get(DetallePedido, detail_id)
    assert (saved.variante_id, saved.pedido_id, saved.cantidad, saved.precio_unitario) == (original["id"], order_id, 2, Decimal("39.90"))
    assert db_session.get(Pedido, order_id).estado == "completado"
    assert db_session.get(Variante, other_id).stock == 7


def test_stock_updates_catalog_availability(staff_client, stored_variant):
    url = f"/variantes/{stored_variant['id']}"
    params = {"modelo": "CristianVarela", "disponible": True}
    assert staff_client.post(f"{url}/ajustes", json={"cantidad": -5}).status_code == 200
    assert staff_client.get("/productos", params=params).json()["total"] == 0
    assert staff_client.post(f"{url}/reposiciones", json={"cantidad": 1}).status_code == 200
    assert staff_client.get("/productos", params=params).json()["total"] == 1


def test_stock_logs_only_after_success(staff_client, stored_variant, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(variant_service, "logger", logger)
    url = f"/variantes/{stored_variant['id']}/ajustes"
    assert staff_client.post(url, json={"cantidad": -6}).status_code == 409
    logger.info.assert_not_called()
    assert staff_client.post(url, json={"cantidad": 1}).status_code == 200
    logger.info.assert_called_once_with("Stock de variante actualizado")


def test_stock_endpoints_documented(staff_client):
    paths = staff_client.get("/openapi.json").json()["paths"]
    for operation in ["reposiciones", "ajustes"]:
        responses = paths[f"/variantes/{{variante_id}}/{operation}"]["post"]["responses"]
        assert {"200", "404", "409", "422"}.issubset(responses)
