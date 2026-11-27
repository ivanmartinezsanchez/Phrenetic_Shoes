from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.modelos import Cliente
from app.services import clientes as client_service


@pytest.mark.parametrize(
    "phone_fields, expected_phone",
    [
        ({}, None),
        ({"telefono": None}, None),
        ({"telefono": "  +34 600 000 000  "}, "+34 600 000 000"),
    ],
)
def test_register_client_persists_normalized_values(
    client, db_session, phone_fields, expected_phone
):
    email = f"cliente-{uuid4()}@example.com"
    response = client.post(
        "/clientes",
        json={
            "nombre": "  Ana Ejemplo  ",
            "email": f"  {email.upper()}  ",
            **phone_fields,
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data == {
        "id": data["id"],
        "nombre": "Ana Ejemplo",
        "email": email,
        "telefono": expected_phone,
        "activo": True,
    }
    assert isinstance(data["id"], int)
    saved = db_session.get(Cliente, data["id"])
    assert saved.email == email
    assert saved.telefono == expected_phone
    assert saved.activo is True


def test_duplicate_email_returns_conflict_and_keeps_session_usable(
    client, db_session, monkeypatch
):
    logger = Mock()
    monkeypatch.setattr(client_service, "logger", logger)
    email = f"duplicado-{uuid4()}@example.com"
    first = client.post("/clientes", json={"nombre": "Primero", "email": email})
    duplicate = client.post(
        "/clientes", json={"nombre": "Segundo", "email": f" {email.upper()} "}
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Ya existe un registro con esos datos"}
    assert db_session.scalar(
        select(func.count()).select_from(Cliente).where(Cliente.email == email)
    ) == 1
    assert db_session.get(Cliente, first.json()["id"]).nombre == "Primero"
    logger.info.assert_called_once_with("Cliente registrado")

    recovered = client.post(
        "/clientes",
        json={"nombre": "Nuevo", "email": f"nuevo-{uuid4()}@example.com"},
    )
    assert recovered.status_code == 201


@pytest.mark.parametrize(
    "changes",
    [
        {"nombre": ""},
        {"nombre": "   "},
        {"nombre": "x" * 121},
        {"nombre": None},
        {"nombre": 123},
        {"nombre": "Nombre\x00invalido"},
        {"email": "correo-invalido"},
        {"email": None},
        {"email": "x" * 255 + "@example.com"},
        {"telefono": ""},
        {"telefono": "   "},
        {"telefono": "1" * 31},
        {"telefono": 123},
        {"telefono": "600\x00123"},
        {"id": 123},
        {"activo": False},
    ],
)
def test_invalid_registration_does_not_insert(client, db_session, changes):
    before = db_session.scalar(select(func.count()).select_from(Cliente))
    response = client.post(
        "/clientes",
        json={
            "nombre": "Cliente de prueba",
            "email": f"prueba-{uuid4()}@example.com",
            **changes,
        },
    )

    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Cliente)) == before


@pytest.mark.parametrize(
    "payload",
    [{}, {"nombre": "Cliente sin correo"}, {"email": "sin-nombre@example.com"}],
)
def test_required_registration_fields(client, db_session, payload):
    before = db_session.scalar(select(func.count()).select_from(Cliente))
    response = client.post("/clientes", json=payload)
    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Cliente)) == before


def test_registration_success_log_omits_customer_values(
    client, monkeypatch
):
    logger = Mock()
    monkeypatch.setattr(client_service, "logger", logger)

    response = client.post(
        "/clientes",
        json={
            "nombre": "Nombre privado de prueba",
            "email": f"privado-{uuid4()}@example.com",
            "telefono": "600123123",
        },
    )

    assert response.status_code == 201
    logger.info.assert_called_once_with("Cliente registrado")


def test_registration_is_documented_in_openapi(client):
    specification = client.get("/openapi.json").json()
    operation = specification["paths"]["/clientes"]["post"]
    assert {"201", "409", "422", "500"}.issubset(operation["responses"])
    schema = specification["components"]["schemas"]["ClienteCreate"]
    assert set(schema["required"]) == {"nombre", "email"}
    assert schema["additionalProperties"] is False



def test_registration_accepts_database_length_boundaries(client):
    email = "a" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 61
    assert len(email) == 254
    response = client.post(
        "/clientes",
        json={"nombre": "Ñ" * 120, "email": email, "telefono": "1" * 30},
    )
    assert response.status_code == 201
    assert response.json()["nombre"] == "Ñ" * 120
    assert response.json()["email"] == email
    assert response.json()["telefono"] == "1" * 30
