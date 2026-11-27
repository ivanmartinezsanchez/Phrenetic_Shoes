from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.modelos import Producto
from app.services import productos as product_service


@pytest.mark.parametrize(
    "price, expected",
    [
        ("49.90", "49.90"),
        (49.9, "49.90"),
        (49, "49.00"),
        ("49.900", "49.90"),
        ("0.01", "0.01"),
        ("99999999.99", "99999999.99"),
    ],
)
def test_register_product_with_exact_money(client, db_session, price, expected):
    response = client.post("/productos", json={"nombre": "  Varela  ", "precio": price})
    assert response.status_code == 201
    data = response.json()
    assert data == {
        "id": data["id"],
        "nombre": "Varela",
        "marca": None,
        "descripcion": None,
        "precio": expected,
        "activo": True,
    }
    saved = db_session.get(Producto, data["id"])
    assert saved.precio == Decimal(expected)
    assert saved.activo is True


@pytest.mark.parametrize(
    "fields, brand, description",
    [
        ({}, None, None),
        ({"marca": None, "descripcion": None}, None, None),
        (
            {"marca": "  Phrenetic  ", "descripcion": "  Texto\ncon formato  "},
            "Phrenetic",
            "  Texto\ncon formato  ",
        ),
        ({"marca": "", "descripcion": ""}, "", ""),
    ],
)
def test_optional_product_fields(client, fields, brand, description):
    response = client.post(
        "/productos", json={"nombre": "WaveSound", "precio": "69.90", **fields}
    )
    assert response.status_code == 201
    assert response.json()["marca"] == brand
    assert response.json()["descripcion"] == description


@pytest.mark.parametrize(
    "changes",
    [
        {"nombre": ""},
        {"nombre": "   "},
        {"nombre": "x" * 151},
        {"nombre": None},
        {"nombre": 123},
        {"nombre": "Nombre\x00invalido"},
        {"marca": "x" * 81},
        {"marca": "Marca\x00invalida"},
        {"descripcion": "Texto\x00invalido"},
        {"descripcion": 123},
        {"precio": 0},
        {"precio": -1},
        {"precio": None},
        {"precio": True},
        {"precio": "NaN"},
        {"precio": "Infinity"},
        {"precio": "-Infinity"},
        {"precio": "0.001"},
        {"precio": "49.901"},
        {"precio": "100000000.00"},
        {"precio": "abc"},
        {"id": 1},
        {"activo": False},
        {"stock": 5},
    ],
)
def test_invalid_product_does_not_insert(client, db_session, changes):
    before = db_session.scalar(select(func.count()).select_from(Producto))
    response = client.post(
        "/productos", json={"nombre": "MonicaOsmo", "precio": "89.90", **changes}
    )
    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Producto)) == before


@pytest.mark.parametrize("payload", [{}, {"nombre": "Varela"}, {"precio": "49.90"}])
def test_product_name_and_price_are_required(client, payload):
    assert client.post("/productos", json=payload).status_code == 422


def test_product_accepts_text_length_boundaries(client):
    response = client.post(
        "/productos",
        json={"nombre": "Ñ" * 150, "precio": "49.90", "marca": "M" * 80},
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Ñ" * 150
    assert response.json()["marca"] == "M" * 80


def test_product_name_is_not_a_database_unique_key(client):
    first = client.post("/productos", json={"nombre": "Varela", "precio": "49.90"})
    second = client.post("/productos", json={"nombre": "Varela", "precio": "59.90"})
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]


def test_additional_model_name_can_be_registered(client):
    response = client.post(
        "/productos", json={"nombre": "Modelo adicional", "precio": "79.90"}
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Modelo adicional"


def test_product_registration_logs_event_only(client, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(product_service, "logger", logger)
    response = client.post(
        "/productos",
        json={"nombre": "Modelo de prueba", "precio": "49.90", "descripcion": "Texto privado"},
    )
    assert response.status_code == 201
    logger.info.assert_called_once_with("Modelo de calzado registrado")


def test_product_registration_is_documented(client):
    specification = client.get("/openapi.json").json()
    operation = specification["paths"]["/productos"]["post"]
    assert {"201", "422", "500"}.issubset(operation["responses"])
    assert "MonicaOsmo" in operation["description"]
    schema = specification["components"]["schemas"]["ProductoCreate"]
    assert set(schema["required"]) == {"nombre", "precio"}
    assert schema["additionalProperties"] is False
    price_schema = specification["components"]["schemas"]["ProductoRead"]["properties"]["precio"]
    assert price_schema["type"] == "string"
