from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.api.dependencies import get_db
from app.config.settings import Settings
from app.db.testing import get_test_database_url
from app.main import app
from app.modelos import Cliente, DetallePedido, Pedido, Producto, Variante

COMMITTED_EMAIL = f"aislamiento-{uuid4()}@example.com"


@pytest.mark.parametrize(
    "development, target",
    [("phrenetic_dev", "phrenetic_dev"), ("phrenetic_test", "phrenetic_test")],
)
def test_rejects_unsafe_database_target(development, target):
    settings = Settings(
        _env_file=None,
        DB_HOST="localhost",
        DB_PORT=5432,
        DB_NAME=development,
        DB_USER="usuario_prueba",
        DB_PASSWORD="clave_ficticia",
        TEST_DATABASE_NAME=target,
    )
    with pytest.raises(ValueError):
        get_test_database_url(settings)


def test_commit_is_available_inside_test(db_session):
    customer = Cliente(nombre="Prueba de aislamiento", email=COMMITTED_EMAIL)
    db_session.add(customer)
    db_session.commit()
    assert db_session.scalar(
        select(Cliente).where(Cliente.email == COMMITTED_EMAIL)
    ) is customer


def test_previous_test_commit_was_rolled_back(db_session):
    assert db_session.scalar(
        select(Cliente).where(Cliente.email == COMMITTED_EMAIL)
    ) is None


def test_server_defaults_sku_and_order_relationships(db_session):
    customer = Cliente(nombre="Cliente ficticio", email=f"{uuid4()}@example.com")
    product = Producto(nombre="CristianVarela", precio=Decimal("49.90"))
    variant = Variante(producto=product, talla="36", color="verde", stock=5)
    order = Pedido(cliente=customer)
    detail = DetallePedido(
        pedido=order, variante=variant, cantidad=2, precio_unitario=product.precio
    )
    db_session.add(detail)
    db_session.flush()

    assert variant.sku == "VAR-36-VER"
    assert variant.activo is True
    assert order.estado == "pendiente"
    assert order.fecha_creacion.tzinfo is not None
    assert detail.variante.producto is product
    assert detail.precio_unitario * detail.cantidad == Decimal("99.80")


def test_client_uses_test_session(client, db_session):
    assert client.get("/health").status_code == 200
    override = app.dependency_overrides[get_db]()
    try:
        assert next(override) is db_session
    finally:
        override.close()
