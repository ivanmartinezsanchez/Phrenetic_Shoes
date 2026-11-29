import csv
import io
import logging
from decimal import Decimal
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.modelos import Cliente, DetallePedido, Pedido, Producto, Variante
from app.schemas.pedido import PedidoCreate, PedidoPage
from app.utils.exceptions import ResourceConflictError, ResourceNotFoundError

from app.services.notifications import enqueue_order_notification
from app.services.cache import invalidate_catalog
from app.services.events import emit_events, catalog_event, stock_event, order_event

logger = logging.getLogger("phrenetic")


def create_order(session: Session, data: PedidoCreate) -> Pedido:
    quantities: dict[int, int] = {}
    for line in data.lineas:
        quantities[line.variante_id] = quantities.get(line.variante_id, 0) + line.cantidad
        if quantities[line.variante_id] > 2147483647:
            raise ResourceConflictError("La cantidad agrupada supera el máximo permitido")

    customer = session.scalar(
        select(Cliente).where(Cliente.id == data.cliente_id).with_for_update()
        .execution_options(populate_existing=True)
    )
    if customer is None:
        raise ResourceNotFoundError("El cliente no existe")
    if not customer.activo:
        raise ResourceConflictError("El cliente está desactivado")

    # La identidad variante/producto es inmutable en PostgreSQL. Primero se
    # bloquean los modelos por ID y luego las variantes, siempre en ese orden.
    product_ids = set(session.scalars(
        select(Variante.producto_id).where(Variante.id.in_(quantities))
    ))
    products = {product.id: product for product in session.scalars(
        select(Producto).where(Producto.id.in_(product_ids)).order_by(Producto.id)
        .with_for_update().execution_options(populate_existing=True)
    )}
    variants = list(session.scalars(
        select(Variante).where(Variante.id.in_(quantities)).order_by(Variante.id)
        .with_for_update().execution_options(populate_existing=True)
    ))
    if len(variants) != len(quantities):
        raise ResourceNotFoundError("Una de las variantes no existe")
    for variant in variants:
        if not variant.activo or not products[variant.producto_id].activo:
            raise ResourceConflictError("El pedido contiene catálogo desactivado")
        if variant.stock < quantities[variant.id]:
            raise ResourceConflictError("Stock insuficiente para completar el pedido")

    order = Pedido(cliente_id=customer.id)
    order.detalles = []
    for variant in variants:
        quantity = quantities[variant.id]
        order.detalles.append(DetallePedido(
            variante_id=variant.id,
            cantidad=quantity,
            precio_unitario=products[variant.producto_id].precio,
        ))
        variant.stock -= quantity
    session.add(order)
    enqueue_order_notification(session, order, "pedido.registrado")
    session.commit()
    invalidate_catalog()
    emit_events([*[stock_event(variant) for variant in variants], catalog_event(), order_event(order, created=True)])
    logger.info("Pedido registrado")
    return order


def _order_read_options():
    return (
        selectinload(Pedido.cliente),
        selectinload(Pedido.detalles).selectinload(DetallePedido.variante),
    )


def list_orders(
    session: Session, limit: int, offset: int,
    cliente_id: int | None = None, estado: str | None = None,
    desde: datetime | None = None, hasta: datetime | None = None,
) -> PedidoPage:
    statement = _filter_orders(select(Pedido), cliente_id, estado, desde, hasta)
    total = session.scalar(select(func.count()).select_from(statement.subquery()))
    orders = session.scalars(
        statement.options(*_order_read_options())
        .order_by(Pedido.fecha_creacion.desc(), Pedido.id.desc())
        .limit(limit).offset(offset)
    ).all()
    return PedidoPage(items=orders, total=total, limit=limit, offset=offset)


def get_order(session: Session, order_id: int, *, cliente_id: int | None = None) -> Pedido:
    statement = select(Pedido).where(Pedido.id == order_id)
    if cliente_id is not None:
        statement = statement.where(Pedido.cliente_id == cliente_id)
    order = session.scalar(statement.options(*_order_read_options()))
    if order is None:
        raise ResourceNotFoundError("El pedido no existe")
    return order


def complete_order(session: Session, order_id: int) -> Pedido:
    order = session.scalar(
        select(Pedido).where(Pedido.id == order_id).with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise ResourceNotFoundError("El pedido no existe")
    if order.estado != "pendiente":
        raise ResourceConflictError("Solo se pueden completar pedidos pendientes")
    order.estado = "completado"
    session.commit()
    emit_events([order_event(order)])
    logger.info("Pedido completado")
    return order


def cancel_order(session: Session, order_id: int) -> Pedido:
    order = session.scalar(
        select(Pedido).where(Pedido.id == order_id).with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise ResourceNotFoundError("El pedido no existe")
    if order.estado != "pendiente":
        raise ResourceConflictError("Solo se pueden cancelar pedidos pendientes")
    details = list(session.scalars(
        select(DetallePedido).where(DetallePedido.pedido_id == order_id)
        .order_by(DetallePedido.variante_id)
    ))
    quantities = {detail.variante_id: detail.cantidad for detail in details}
    variants = list(session.scalars(
        select(Variante).where(Variante.id.in_(quantities)).order_by(Variante.id)
        .with_for_update().execution_options(populate_existing=True)
    ))
    # Validar todas las devoluciones antes de modificar existencias.
    for variant in variants:
        if variant.stock + quantities[variant.id] > 2147483647:
            raise ResourceConflictError("La devolución supera el stock máximo permitido")
    for variant in variants:
        variant.stock += quantities[variant.id]
    order.estado = "cancelado"
    enqueue_order_notification(session, order, "pedido.cancelado")
    session.commit()
    invalidate_catalog()
    emit_events([*[stock_event(variant) for variant in variants], catalog_event(), order_event(order)])
    logger.info("Pedido cancelado")
    return order


def _filter_orders(statement, cliente_id, estado, desde, hasta):
    if cliente_id is not None:
        statement = statement.where(Pedido.cliente_id == cliente_id)
    if estado is not None:
        statement = statement.where(Pedido.estado == estado)
    if desde is not None:
        statement = statement.where(Pedido.fecha_creacion >= desde)
    if hasta is not None:
        statement = statement.where(Pedido.fecha_creacion <= hasta)
    return statement


def _csv_text(value: str) -> str:
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_orders_csv(
    session: Session, cliente_id: int | None = None, estado: str | None = None,
    desde: datetime | None = None, hasta: datetime | None = None,
) -> bytes:
    totals = select(
        DetallePedido.pedido_id,
        func.sum(DetallePedido.cantidad * DetallePedido.precio_unitario).label("importe"),
    ).group_by(DetallePedido.pedido_id).subquery()
    statement = select(
        Pedido.id, Pedido.fecha_creacion, Pedido.cliente_id, Cliente.nombre,
        Pedido.estado, func.coalesce(totals.c.importe, Decimal("0.00")),
    ).join(Cliente, Cliente.id == Pedido.cliente_id).outerjoin(totals, totals.c.pedido_id == Pedido.id)
    statement = _filter_orders(statement, cliente_id, estado, desde, hasta).order_by(
        Pedido.fecha_creacion.desc(), Pedido.id.desc()
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(["id", "fecha_creacion", "cliente_id", "cliente_nombre", "estado", "total"])
    for order_id, date, customer_id, name, state, total in session.execute(statement):
        writer.writerow([order_id, date.isoformat(), customer_id, _csv_text(name), state, format(total, ".2f")])
    return output.getvalue().encode("utf-8-sig")
