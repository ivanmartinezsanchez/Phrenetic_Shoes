from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.modelos import Cliente, DetallePedido, Pedido, Producto, Variante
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

@pytest.fixture
def stored_clients(db_session):
    records = [
        Cliente(
            nombre="Mismo nombre",
            email=f"listado-{uuid4()}@example.com",
            telefono="+34 600 000 000" if index == 0 else None,
            activo=index != 1,
        )
        for index in range(3)
    ]
    db_session.add_all(records)
    db_session.commit()
    expected = [
        {
            "id": record.id,
            "nombre": record.nombre,
            "email": record.email,
            "telefono": record.telefono,
            "activo": record.activo,
        }
        for record in records
    ]
    db_session.expunge_all()
    return sorted(expected, key=lambda item: item["id"])


def test_empty_client_list(client):
    response = client.get("/clientes")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_defaults_include_active_and_inactive(client, stored_clients):
    response = client.get("/clientes")
    assert response.status_code == 200
    assert response.json() == {
        "items": stored_clients,
        "total": 3,
        "limit": 20,
        "offset": 0,
    }


@pytest.mark.parametrize("active", [True, False])
def test_client_filter_applies_to_results_and_total(client, stored_clients, active):
    response = client.get("/clientes", params={"activo": str(active).lower(), "limit": 1})
    expected = [item for item in stored_clients if item["activo"] is active]
    assert response.status_code == 200
    assert response.json() == {
        "items": expected[:1],
        "total": len(expected),
        "limit": 1,
        "offset": 0,
    }


def test_client_pagination_has_stable_id_order(client, stored_clients):
    first = client.get("/clientes", params={"limit": 2, "offset": 0})
    second = client.get("/clientes", params={"limit": 2, "offset": 2})
    assert first.status_code == second.status_code == 200
    assert first.json()["items"] == stored_clients[:2]
    assert second.json()["items"] == stored_clients[2:]
    assert first.json()["total"] == second.json()["total"] == 3
    assert second.json()["offset"] == 2


@pytest.mark.parametrize("offset", [100, 9223372036854775807])
def test_page_beyond_results_keeps_total(client, stored_clients, offset):
    response = client.get("/clientes", params={"limit": 100, "offset": offset})
    assert response.status_code == 200
    assert response.json() == {
        "items": [], "total": 3, "limit": 100, "offset": offset
    }


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": 101},
        {"limit": "abc"},
        {"offset": -1},
        {"offset": 9223372036854775808},
        {"offset": "abc"},
        {"activo": "desconocido"},
    ],
)
def test_invalid_pagination_and_filters(client, db_session, stored_clients, params):
    response = client.get("/clientes", params=params)
    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Cliente)) == 3


@pytest.mark.parametrize("index", [0, 1])
def test_read_active_or_inactive_client(client, stored_clients, index):
    expected = stored_clients[index]
    response = client.get(f"/clientes/{expected['id']}")
    assert response.status_code == 200
    assert response.json() == expected


def test_missing_client_returns_not_found(client):
    response = client.get("/clientes/9223372036854775807")
    assert response.status_code == 404
    assert response.json() == {"detail": "El cliente no existe"}


@pytest.mark.parametrize("client_id", ["abc", "0", "-1", "9223372036854775808"])
def test_invalid_client_id(client, client_id):
    response = client.get(f"/clientes/{client_id}")
    assert response.status_code == 422


def test_read_preserves_existing_stored_email(client, db_session):
    record = Cliente(nombre="Dato anterior", email="correo-anterior")
    db_session.add(record)
    db_session.flush()
    response = client.get(f"/clientes/{record.id}")
    listing = client.get("/clientes")
    assert response.status_code == 200
    assert response.json()["email"] == "correo-anterior"
    assert listing.status_code == 200
    assert listing.json()["items"][0]["email"] == "correo-anterior"


def test_client_read_endpoints_are_documented(client):
    specification = client.get("/openapi.json").json()
    listing = specification["paths"]["/clientes"]["get"]
    individual = specification["paths"]["/clientes/{cliente_id}"]["get"]
    parameters = {item["name"]: item for item in listing["parameters"]}
    assert {"limit", "offset", "activo"}.issubset(parameters)
    assert parameters["limit"]["schema"]["default"] == 20
    assert parameters["limit"]["schema"]["maximum"] == 100
    assert {"200", "404", "422"}.issubset(individual["responses"])

@pytest.mark.parametrize(
    "phone_fields, expected_phone",
    [
        ({}, None),
        ({"telefono": None}, None),
        ({"telefono": "  +34 699 000 000  "}, "+34 699 000 000"),
    ],
)
def test_replace_client_validates_and_persists(
    client, db_session, stored_clients, phone_fields, expected_phone
):
    original = stored_clients[0]
    email = f"actualizado-{uuid4()}@example.com"
    response = client.put(
        f"/clientes/{original['id']}",
        json={"nombre": "  Nombre actualizado  ", "email": f" {email.upper()} ", **phone_fields},
    )

    assert response.status_code == 200
    expected = {
        "id": original["id"],
        "nombre": "Nombre actualizado",
        "email": email,
        "telefono": expected_phone,
        "activo": True,
    }
    assert response.json() == expected
    assert client.get(f"/clientes/{original['id']}").json() == expected
    assert db_session.get(Cliente, original["id"]).email == email


def test_replace_client_can_keep_its_own_email(client, stored_clients):
    original = stored_clients[0]
    response = client.put(
        f"/clientes/{original['id']}",
        json={"nombre": "Nombre corregido", "email": original["email"].upper()},
    )
    assert response.status_code == 200
    assert response.json()["email"] == original["email"]


def test_duplicate_update_rolls_back_all_changes(
    client, stored_clients, monkeypatch
):
    logger = Mock()
    monkeypatch.setattr(client_service, "logger", logger)
    original = stored_clients[0]
    response = client.put(
        f"/clientes/{original['id']}",
        json={
            "nombre": "Cambio que debe revertirse",
            "email": stored_clients[1]["email"].upper(),
            "telefono": "699999999",
        },
    )

    assert response.status_code == 409
    assert client.get(f"/clientes/{original['id']}").json() == original
    logger.info.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"nombre": ""},
        {"nombre": "   "},
        {"nombre": None},
        {"email": "correo-invalido"},
        {"email": None},
        {"telefono": ""},
        {"telefono": "1" * 31},
        {"activo": True},
        {"id": 999},
    ],
)
def test_invalid_update_preserves_record(client, stored_clients, changes):
    original = stored_clients[0]
    response = client.put(
        f"/clientes/{original['id']}",
        json={
            "nombre": original["nombre"],
            "email": original["email"],
            "telefono": original["telefono"],
            **changes,
        },
    )
    assert response.status_code == 422
    assert client.get(f"/clientes/{original['id']}").json() == original


@pytest.mark.parametrize(
    "payload",
    [{}, {"nombre": "Falta correo"}, {"email": "falta-nombre@example.com"}],
)
def test_replace_requires_name_and_email(client, stored_clients, payload):
    original = stored_clients[0]
    response = client.put(f"/clientes/{original['id']}", json=payload)
    assert response.status_code == 422
    assert client.get(f"/clientes/{original['id']}").json() == original


def test_editing_inactive_client_keeps_inactive_state(client, stored_clients):
    original = stored_clients[1]
    response = client.put(
        f"/clientes/{original['id']}",
        json={"nombre": "Inactivo corregido", "email": original["email"]},
    )
    assert response.status_code == 200
    assert response.json()["activo"] is False


def test_deactivation_is_idempotent_and_still_queryable(
    client, db_session, stored_clients, monkeypatch
):
    logger = Mock()
    monkeypatch.setattr(client_service, "logger", logger)
    original = stored_clients[0]
    expected = {**original, "activo": False}

    first = client.delete(f"/clientes/{original['id']}")
    repeated = client.delete(f"/clientes/{original['id']}")

    assert first.status_code == repeated.status_code == 200
    assert first.json() == repeated.json() == expected
    assert client.get(f"/clientes/{original['id']}").json() == expected
    assert db_session.get(Cliente, original["id"]).activo is False
    inactive = client.get("/clientes", params={"activo": "false"}).json()
    assert inactive["total"] == 2
    assert original["id"] in [item["id"] for item in inactive["items"]]
    logger.info.assert_called_once_with("Cliente desactivado")


def test_deactivation_preserves_order_history_and_stock(
    client, db_session, stored_clients
):
    original = stored_clients[0]
    product = Producto(nombre="Varela", precio=Decimal("49.90"))
    variant = Variante(producto=product, talla="38", color="verde", stock=3)
    order = Pedido(cliente_id=original["id"])
    detail = DetallePedido(
        pedido=order, variante=variant, cantidad=2, precio_unitario=Decimal("49.90")
    )
    db_session.add(detail)
    db_session.commit()
    order_id, detail_id, variant_id = order.id, detail.id, variant.id
    db_session.expunge_all()

    response = client.delete(f"/clientes/{original['id']}")

    assert response.status_code == 200
    assert response.json()["activo"] is False
    saved_order = db_session.get(Pedido, order_id)
    saved_detail = db_session.get(DetallePedido, detail_id)
    assert saved_order.cliente_id == original["id"]
    assert saved_order.estado == "pendiente"
    assert saved_detail.pedido_id == order_id
    assert saved_detail.cantidad == 2
    assert saved_detail.precio_unitario == Decimal("49.90")
    assert db_session.get(Variante, variant_id).stock == 3


@pytest.mark.parametrize("method", ["put", "delete"])
def test_mutating_missing_client_returns_404(client, method):
    kwargs = {}
    if method == "put":
        kwargs["json"] = {"nombre": "Cliente ficticio", "email": "nuevo@example.com"}
    response = getattr(client, method)("/clientes/9223372036854775807", **kwargs)
    assert response.status_code == 404
    assert response.json() == {"detail": "El cliente no existe"}


@pytest.mark.parametrize("method", ["put", "delete"])
@pytest.mark.parametrize("client_id", ["abc", "0", "-1", "9223372036854775808"])
def test_invalid_id_in_client_mutation(client, method, client_id):
    kwargs = {}
    if method == "put":
        kwargs["json"] = {"nombre": "Cliente ficticio", "email": "nuevo@example.com"}
    response = getattr(client, method)(f"/clientes/{client_id}", **kwargs)
    assert response.status_code == 422


def test_update_success_logs_event_only(client, stored_clients, monkeypatch):
    logger = Mock()
    monkeypatch.setattr(client_service, "logger", logger)
    original = stored_clients[0]
    response = client.put(
        f"/clientes/{original['id']}",
        json={"nombre": "Dato personal de prueba", "email": original["email"]},
    )
    assert response.status_code == 200
    logger.info.assert_called_once_with("Cliente actualizado")


def test_client_mutations_are_documented(client):
    paths = client.get("/openapi.json").json()["paths"]
    methods = paths["/clientes/{cliente_id}"]
    assert {"200", "404", "409", "422"}.issubset(methods["put"]["responses"])
    assert {"200", "404", "422"}.issubset(methods["delete"]["responses"])
    assert methods["put"]["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ClienteCreate"
    }
