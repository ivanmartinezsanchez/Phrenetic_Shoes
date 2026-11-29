"""Pruebas del control reutilizable; la ruta de prueba no pertenece a la API."""

from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_db, get_jwt_settings, require_staff
from app.modelos import Cliente, Usuario
from app.utils.tokens import create_access_token


@pytest.fixture
def staff_client(db_session, auth_runtime):
    application = FastAPI()

    @application.get("/solo-personal")
    def staff_only(user: Annotated[Usuario, Depends(require_staff)]):
        return {"id": user.id, "rol": user.rol}

    application.dependency_overrides[get_db] = lambda: db_session
    application.dependency_overrides[get_jwt_settings] = lambda: auth_runtime[0]
    with TestClient(application) as test_client:
        yield test_client


def make_account(session, role):
    user = Usuario(nombre="Prueba permisos", email="permisos@example.com",
                   password_hash="hash_ficticio_no_utilizable", rol=role)
    if role == "cliente":
        user.cliente = Cliente(nombre="Cliente permisos", email="permisos@example.com")
    session.add(user)
    session.commit()
    return user


def authorization(user, settings):
    return {"Authorization": "Bearer " + create_access_token(user.id, settings=settings)}


@pytest.mark.parametrize("role", ["admin", "operador"])
def test_staff_roles_are_allowed(staff_client, db_session, auth_runtime, role):
    user = make_account(db_session, role)
    response = staff_client.get("/solo-personal", headers=authorization(user, auth_runtime[0]))
    assert response.status_code == 200
    assert response.json() == {"id": user.id, "rol": role}


def test_customer_is_forbidden(staff_client, db_session, auth_runtime):
    user = make_account(db_session, "cliente")
    response = staff_client.get("/solo-personal", headers=authorization(user, auth_runtime[0]))
    assert response.status_code == 403
    assert response.json() == {"detail": "No tienes permiso para esta operación"}
    assert "www-authenticate" not in response.headers


@pytest.mark.parametrize("header", [None, "Bearer invalido"])
def test_staff_requires_valid_authentication(staff_client, header):
    response = staff_client.get("/solo-personal", headers={} if header is None else {"Authorization": header})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_inactive_admin_is_rejected(staff_client, db_session, auth_runtime):
    user = make_account(db_session, "admin")
    headers = authorization(user, auth_runtime[0])
    user.activo = False
    db_session.commit()
    assert staff_client.get("/solo-personal", headers=headers).status_code == 401


def test_role_changes_apply_to_existing_token(staff_client, db_session, auth_runtime):
    user = make_account(db_session, "admin")
    headers = authorization(user, auth_runtime[0])
    assert staff_client.get("/solo-personal", headers=headers).status_code == 200
    user.rol = "cliente"
    user.cliente = Cliente(nombre="Ficha vinculada", email="vinculada@example.com")
    db_session.commit()
    assert staff_client.get("/solo-personal", headers=headers).status_code == 403


INTERNAL_OPERATIONS = [
    ("post", "/productos/9223372036854775807/reactivar", None),
    ("post", "/variantes/9223372036854775807/reactivar", None),
    ("post", "/clientes/9223372036854775807/reactivar", None),
    ("post", "/clientes", {}), ("get", "/clientes", None),
    ("get", "/clientes/9223372036854775807", None),
    ("put", "/clientes/9223372036854775807", {}),
    ("delete", "/clientes/9223372036854775807", None),
    ("post", "/productos", {}),
    ("put", "/productos/9223372036854775807", {}),
    ("delete", "/productos/9223372036854775807", None),
    ("post", "/variantes", {}),
    ("delete", "/variantes/9223372036854775807", None),
    ("post", "/variantes/9223372036854775807/reposiciones", {"cantidad": 1}),
    ("post", "/variantes/9223372036854775807/ajustes", {"cantidad": 1}),
]


@pytest.mark.parametrize("method,path,body", INTERNAL_OPERATIONS)
@pytest.mark.parametrize("role", [None, "admin", "operador", "cliente"])
def test_internal_routes_enforce_permissions(client, db_session, auth_runtime, method, path, body, role):
    headers = {}
    if role is not None:
        user = make_account(db_session, role)
        headers = authorization(user, auth_runtime[0])
    kwargs = {"headers": headers}
    if body is not None:
        kwargs["json"] = body
    response = client.request(method, path, **kwargs)
    if role is None:
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
    elif role == "cliente":
        assert response.status_code == 403
    else:
        # Entrada vacía: 422; ID inexistente: 404; listado válido: 200.
        expected = 422 if body == {} else (200 if path == "/clientes" else 404)
        assert response.status_code == expected


@pytest.mark.parametrize("path", ["/productos", "/productos/1", "/variantes/1", "/variantes/sku/VAR-36-VER"])
def test_catalog_requires_authentication(client, auth_runtime, path):
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("role", ["admin", "operador", "cliente"])
def test_catalog_visibility_and_direct_access(client, db_session, auth_runtime, role):
    from decimal import Decimal
    from app.modelos import Producto, Variante
    user = make_account(db_session, role)
    visible = Producto(nombre="CristianVarela", precio=Decimal("49.90"))
    hidden = Producto(nombre="WaveSound", precio=Decimal("59.90"), activo=False)
    empty = Producto(nombre="MonicaOsmo", precio=Decimal("69.90"))
    variants = [
        Variante(producto=visible, talla="36", color="verde", stock=3),
        Variante(producto=visible, talla="37", color="verde", stock=0),
        Variante(producto=visible, talla="38", color="verde", stock=3, activo=False),
        Variante(producto=hidden, talla="36", color="verde", stock=3),
    ]
    db_session.add_all(variants + [empty])
    db_session.commit()
    headers = authorization(user, auth_runtime[0])
    customer = role == "cliente"
    listing = client.get("/productos", headers=headers).json()
    assert listing["total"] == (1 if customer else 3)
    assert len(listing["items"][0]["variantes"]) == (1 if customer else 3)
    for variant in variants:
        expected = 404 if customer and variant.id != variants[0].id else 200
        assert client.get(f"/variantes/{variant.id}", headers=headers).status_code == expected
        assert client.get(f"/variantes/sku/{variant.sku}", headers=headers).status_code == expected
    product = client.get(f"/productos/{visible.id}", headers=headers)
    assert product.status_code == 200
    assert len(product.json()["variantes"]) == (1 if customer else 3)
    for product_id in (hidden.id, empty.id):
        assert client.get(f"/productos/{product_id}", headers=headers).status_code == (404 if customer else 200)
    for query in ("activo=false", "disponible=false"):
        assert client.get("/productos?" + query, headers=headers).status_code == (403 if customer else 200)
    filtered = client.get("/productos?talla=37", headers=headers).json()
    assert filtered["total"] == (0 if customer else 1)


ORDER_OPERATIONS = [
    ("post", "/pedidos", {}), ("get", "/pedidos", None),
    ("get", "/pedidos/exportar.csv", None), ("get", "/pedidos/1", None),
    ("post", "/pedidos/1/completar", None), ("post", "/pedidos/1/cancelar", None),
]


@pytest.mark.parametrize("method,path,body", ORDER_OPERATIONS)
@pytest.mark.parametrize("inactive", [False, True])
def test_order_routes_reject_missing_or_inactive_account(client, db_session, auth_runtime, method, path, body, inactive):
    headers = {}
    if inactive:
        user = make_account(db_session, "admin")
        headers = authorization(user, auth_runtime[0])
        user.activo = False
        db_session.commit()
    kwargs = {"headers": headers}
    if body is not None:
        kwargs["json"] = body
    response = client.request(method, path, **kwargs)
    assert response.status_code == 401


@pytest.fixture
def order_accounts(db_session):
    from decimal import Decimal
    from app.modelos import Producto, Variante, Pedido, DetallePedido
    users = []
    for index in range(2):
        user = Usuario(nombre=f"Cuenta {index}", email=f"cuenta{index}@example.com",
                       password_hash="hash_ficticio_no_utilizable", rol="cliente",
                       cliente=Cliente(nombre=f"Ficha {index}", email=f"ficha{index}@example.com"))
        db_session.add(user)
        users.append(user)
    variant = Variante(producto=Producto(nombre="CristianVarela", precio=Decimal("49.90")),
                       talla="36", color="verde", stock=10)
    db_session.add(variant)
    db_session.flush()
    orders = [Pedido(cliente_id=user.cliente_id, detalles=[DetallePedido(
        variante_id=variant.id, cantidad=1, precio_unitario=Decimal("49.90"))]) for user in users]
    db_session.add_all(orders)
    db_session.commit()
    return users, orders, variant


@pytest.mark.parametrize("role", ["admin", "operador", "cliente"])
def test_order_visibility_list_totals_filters_and_csv(client, db_session, auth_runtime, order_accounts, role):
    import csv
    import io
    users, orders, _ = order_accounts
    user = users[0] if role == "cliente" else make_account(db_session, role)
    headers = authorization(user, auth_runtime[0])
    expected = {orders[0].id} if role == "cliente" else {order.id for order in orders}
    response = client.get("/pedidos?limit=1", headers=headers)
    assert response.status_code == 200
    assert response.json()["total"] == len(expected)
    assert {row["id"] for row in response.json()["items"]} <= expected
    for order in orders:
        response = client.get(f"/pedidos/{order.id}", headers=headers)
        assert response.status_code == (200 if order.id in expected else 404)
        if order.id not in expected:
            assert users[1].email not in response.text
    download = client.get("/pedidos/exportar.csv", headers=headers)
    assert download.status_code == 200
    rows = list(csv.DictReader(io.StringIO(download.content.decode("utf-8-sig"))))
    assert {int(row["id"]) for row in rows} == expected
    for endpoint in ("/pedidos", "/pedidos/exportar.csv"):
        own = client.get(endpoint, params={"cliente_id": users[0].cliente_id}, headers=headers)
        assert own.status_code == 200
        other = client.get(endpoint, params={"cliente_id": users[1].cliente_id}, headers=headers)
        assert other.status_code == (403 if role == "cliente" else 200)
    assert client.get("/pedidos?offset=1", headers=headers).json()["total"] == len(expected)


@pytest.mark.parametrize("role", ["admin", "operador", "cliente"])
def test_create_order_checks_owner_before_stock_changes(client, db_session, auth_runtime, order_accounts, role):
    from sqlalchemy import func, select
    from app.modelos import Pedido
    users, _, variant = order_accounts
    user = users[0] if role == "cliente" else make_account(db_session, role)
    headers = authorization(user, auth_runtime[0])
    body = {"cliente_id": users[1].cliente_id, "lineas": [{"variante_id": variant.id, "cantidad": 2}]}
    response = client.post("/pedidos", json=body, headers=headers)
    assert response.status_code == (403 if role == "cliente" else 201)
    db_session.refresh(variant)
    assert variant.stock == (10 if role == "cliente" else 8)
    assert db_session.scalar(select(func.count()).select_from(Pedido)) == (2 if role == "cliente" else 3)
    if role == "cliente":
        body["cliente_id"] = user.cliente_id
        response = client.post("/pedidos", json=body, headers=headers)
        assert response.status_code == 201
        assert response.json()["cliente_id"] == user.cliente_id
        assert response.json()["total"] == "99.80"


@pytest.mark.parametrize("operation", ["completar", "cancelar"])
@pytest.mark.parametrize("role", ["admin", "operador", "cliente"])
def test_order_lifecycle_requires_staff(client, db_session, auth_runtime, order_accounts, operation, role):
    users, orders, variant = order_accounts
    user = users[0] if role == "cliente" else make_account(db_session, role)
    headers = authorization(user, auth_runtime[0])
    for order in orders:
        response = client.post(f"/pedidos/{order.id}/{operation}", headers=headers)
        assert response.status_code == (403 if role == "cliente" else 200)
        db_session.refresh(order)
        assert order.estado == ("pendiente" if role == "cliente" else "completado" if operation == "completar" else "cancelado")
    db_session.refresh(variant)
    assert variant.stock == (12 if role != "cliente" and operation == "cancelar" else 10)


def test_inactive_customer_cannot_access_orders(client, db_session, auth_runtime, order_accounts):
    users, orders, _ = order_accounts
    headers = authorization(users[0], auth_runtime[0])
    users[0].cliente.activo = False
    db_session.commit()
    for path in ("/pedidos", "/pedidos/exportar.csv", f"/pedidos/{orders[0].id}"):
        assert client.get(path, headers=headers).status_code == 401
