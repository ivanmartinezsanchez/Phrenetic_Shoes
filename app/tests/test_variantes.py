from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import event, func, select

from app.modelos import Producto, Variante
from app.services import variantes as variant_service


@pytest.fixture
def variant_product(db_session):
    product = Producto(nombre="Varela", precio=Decimal("49.90"))
    db_session.add(product)
    db_session.commit()
    return product.id


@pytest.mark.parametrize("name, code", [
    ("Varela", "VAR"), ("WaveSound", "WAVE"), ("MonicaOsmo", "MON"),
])
@pytest.mark.parametrize("size", ["36", "37", "38", "39", "40"])
@pytest.mark.parametrize("color, suffix", [("verde", "VER"), ("amarillo", "AMA"), ("rojo", "ROJ")])
def test_create_all_catalog_combinations(client, db_session, name, code, size, color, suffix):
    product = Producto(nombre=name, precio=Decimal("49.90"))
    db_session.add(product)
    db_session.commit()
    response = client.post("/variantes", json={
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
    catalog = client.get(f"/productos/{product.id}").json()
    assert catalog["precio"] == "49.90"
    assert catalog["variantes"] == [data]


@pytest.mark.parametrize("stock, expected", [(None, 0), (0, 0), (2147483647, 2147483647)])
def test_initial_stock_default_and_bounds(client, variant_product, stock, expected):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde"}
    if stock is not None:
        payload["stock"] = stock
    response = client.post("/variantes", json=payload)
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
def test_invalid_variant_does_not_insert(client, db_session, variant_product, changes):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde", **changes}
    response = client.post("/variantes", json=payload)
    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 0


@pytest.mark.parametrize("missing", ["producto_id", "talla", "color"])
def test_variant_required_fields(client, variant_product, missing):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde"}
    del payload[missing]
    assert client.post("/variantes", json=payload).status_code == 422


def test_variant_missing_product_is_404(client, db_session):
    response = client.post("/variantes", json={
        "producto_id": 9223372036854775807, "talla": "36", "color": "verde",
    })
    assert response.status_code == 404
    assert response.json() == {"detail": "El modelo de calzado no existe"}
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 0


@pytest.mark.parametrize("name, active", [("Varela", False), ("Nuevo modelo", True)])
def test_variant_rejects_inactive_or_uncoded_product(client, db_session, name, active):
    product = Producto(nombre=name, precio=Decimal("49.90"), activo=active)
    db_session.add(product)
    db_session.commit()
    response = client.post("/variantes", json={"producto_id": product.id, "talla": "36", "color": "verde"})
    assert response.status_code == 409
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 0


@pytest.mark.parametrize("duplicate_model", [False, True])
def test_duplicate_variant_or_global_sku_rolls_back_and_session_recovers(client, db_session, variant_product, duplicate_model):
    payload = {"producto_id": variant_product, "talla": "36", "color": "verde", "stock": 4}
    first = client.post("/variantes", json=payload)
    assert first.status_code == 201
    if duplicate_model:
        second_product = Producto(nombre="Varela", precio=Decimal("59.90"))
        db_session.add(second_product)
        db_session.commit()
        payload["producto_id"] = second_product.id
    conflict = client.post("/variantes", json={**payload, "stock": 99})
    assert conflict.status_code == 409
    db_session.expunge_all()
    saved = db_session.get(Variante, first.json()["id"])
    assert saved.stock == 4
    assert db_session.scalar(select(func.count()).select_from(Variante)) == 1
    recovered = client.post("/variantes", json={**payload, "talla": "37"})
    assert recovered.status_code == 201
    assert recovered.json()["sku"] == "VAR-37-VER"


def test_inactive_variant_still_reserves_combination(client, db_session, variant_product):
    saved = Variante(producto_id=variant_product, talla="36", color="verde", stock=0, activo=False)
    db_session.add(saved)
    db_session.commit()
    response = client.post("/variantes", json={"producto_id": variant_product, "talla": "36", "color": "verde"})
    assert response.status_code == 409


def test_sku_is_omitted_from_insert_and_generated_by_database(client, db_session, variant_product):
    inserts = []
    def record(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO variantes"):
            inserts.append(statement)
    connection = db_session.connection()
    event.listen(connection, "before_cursor_execute", record)
    try:
        response = client.post("/variantes", json={"producto_id": variant_product, "talla": "38", "color": "rojo"})
    finally:
        event.remove(connection, "before_cursor_execute", record)
    assert response.status_code == 201
    assert len(inserts) == 1
    columns = inserts[0].split("VALUES", 1)[0]
    assert "sku" not in columns
    assert response.json()["sku"] == "VAR-38-ROJ"


def test_variant_creation_prevents_later_product_rename(client, variant_product):
    assert client.post("/variantes", json={"producto_id": variant_product, "talla": "36", "color": "verde"}).status_code == 201
    assert client.put(f"/productos/{variant_product}", json={"nombre": "WaveSound", "precio": "49.90"}).status_code == 409


def test_sku_name_normalization_matches_trigger(client, db_session):
    product = Producto(nombre="  wAvEsOuNd  ", precio=Decimal("69.90"))
    db_session.add(product)
    db_session.commit()
    response = client.post("/variantes", json={"producto_id": product.id, "talla": "40", "color": "amarillo"})
    assert response.status_code == 201
    assert response.json()["sku"] == "WAVE-40-AMA"


def test_variant_logs_only_static_event(client, variant_product, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(variant_service, "logger", logger)
    assert client.post("/variantes", json={"producto_id": variant_product, "talla": "36", "color": "verde"}).status_code == 201
    logger.info.assert_called_once_with("Variante registrada")


def test_variant_creation_documented(client):
    specification = client.get("/openapi.json").json()
    operation = specification["paths"]["/variantes"]["post"]
    assert {"201", "404", "409", "422"}.issubset(operation["responses"])
    schema = specification["components"]["schemas"]["VarianteCreate"]
    assert set(schema["required"]) == {"producto_id", "talla", "color"}
    assert set(schema["properties"]) == {"producto_id", "talla", "color", "stock"}
    assert schema["additionalProperties"] is False
