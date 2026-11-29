from decimal import Decimal
from unittest.mock import Mock

import pytest

from app.modelos import Cliente, DetallePedido, Pedido, Producto, Variante
from app.services import productos, variantes


@pytest.fixture
def catalog_history(db_session):
    product = Producto(nombre="CristianVarela", precio=Decimal("49.90"), marca="Marca de prueba")
    variant = Variante(producto=product, talla="38", color="verde", stock=7)
    customer = Cliente(nombre="Cliente de prueba", email="reactivacion.catalogo@example.com")
    order = Pedido(cliente=customer, estado="completado")
    line = DetallePedido(pedido=order, variante=variant, cantidad=2, precio_unitario=Decimal("39.90"))
    db_session.add(line)
    db_session.commit()
    return product.id, variant.id, order.id, line.id


@pytest.mark.parametrize("resource", ["productos", "variantes"])
def test_reactivation_is_idempotent_and_preserves_history(staff_client, db_session, catalog_history, monkeypatch, resource):
    product_id, variant_id, order_id, line_id = catalog_history
    item_id = product_id if resource == "productos" else variant_id
    url = f"/{resource}/{item_id}"
    before = staff_client.get(url).json()
    assert staff_client.delete(url).status_code == 200
    module = productos if resource == "productos" else variantes
    invalidation, publication, logger = Mock(), Mock(), Mock()
    monkeypatch.setattr(module, "invalidate_catalog", invalidation)
    monkeypatch.setattr(module, "emit_events", publication)
    monkeypatch.setattr(module, "logger", logger)
    for _ in range(2):
        response = staff_client.post(url + "/reactivar")
        assert response.status_code == 200
        expected = {key: value for key, value in before.items() if key != "variantes"}
        assert response.json() == expected
    invalidation.assert_called_once()
    publication.assert_called_once()
    assert [event.tipo for event in publication.call_args.args[0]] == ["catalogo.actualizado"]
    logger.info.assert_called_once()
    db_session.expunge_all()
    assert db_session.get(Producto, product_id).precio == Decimal("49.90")
    variant = db_session.get(Variante, variant_id)
    assert (variant.sku, variant.stock, variant.talla, variant.color) == ("VAR-38-VER", 7, "38", "verde")
    assert db_session.get(Pedido, order_id).estado == "completado"
    line = db_session.get(DetallePedido, line_id)
    assert (line.cantidad, line.precio_unitario, line.pedido_id) == (2, Decimal("39.90"), order_id)


def test_reactivating_product_does_not_reactivate_variant(staff_client, catalog_history):
    product_id, variant_id, *_ = catalog_history
    staff_client.delete(f"/variantes/{variant_id}")
    staff_client.delete(f"/productos/{product_id}")
    assert staff_client.post(f"/productos/{product_id}/reactivar").json()["activo"] is True
    assert staff_client.get(f"/variantes/{variant_id}").json()["activo"] is False
    assert staff_client.get("/productos?disponible=true").json()["total"] == 0


def test_variant_reactivation_requires_active_model_and_stock_for_availability(staff_client, catalog_history):
    product_id, variant_id, *_ = catalog_history
    staff_client.delete(f"/productos/{product_id}")
    staff_client.delete(f"/variantes/{variant_id}")
    assert staff_client.post(f"/variantes/{variant_id}/reactivar").json()["activo"] is True
    assert staff_client.get(f"/productos/{product_id}").json()["activo"] is False
    assert staff_client.get("/productos?disponible=true").json()["total"] == 0
    staff_client.post(f"/productos/{product_id}/reactivar")
    assert staff_client.get("/productos?disponible=true").json()["total"] == 1
    staff_client.post(f"/variantes/{variant_id}/ajustes", json={"cantidad": -7})
    assert staff_client.get("/productos?disponible=true").json()["total"] == 0


@pytest.mark.parametrize("resource", ["productos", "variantes"])
@pytest.mark.parametrize("item_id, expected", [("9223372036854775807", 404), ("0", 422), ("-1", 422), ("abc", 422), ("9223372036854775808", 422)])
def test_reactivation_rejects_missing_or_invalid_id(staff_client, resource, item_id, expected):
    assert staff_client.post(f"/{resource}/{item_id}/reactivar").status_code == expected
