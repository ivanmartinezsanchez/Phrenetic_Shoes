import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos import Producto, Variante
from app.schemas.variante import VarianteCreate
from app.utils.exceptions import ResourceConflictError, ResourceNotFoundError

from app.services.cache import invalidate_catalog
from app.services.events import emit_events, catalog_event, stock_event, order_event

logger = logging.getLogger("phrenetic")


def create_variant(session: Session, data: VarianteCreate) -> Variante:
    # El mismo bloqueo que usa la edición del modelo evita renombrados o bajas
    # simultáneos entre comprobar el nombre y generar el SKU en PostgreSQL.
    product = session.scalar(
        select(Producto).where(Producto.id == data.producto_id).with_for_update()
    )
    if product is None:
        raise ResourceNotFoundError("El modelo de calzado no existe")
    if not product.activo:
        raise ResourceConflictError("No se pueden crear variantes de un modelo desactivado")
    # Reproduce lower(btrim(nombre)) del trigger; el SKU lo genera solo la base.
    if product.nombre.strip(" ").lower() not in {"cristianvarela", "wavesound", "monicaosmo"}:
        raise ResourceConflictError("El modelo necesita un código SKU acordado antes de crear variantes")
    variant = Variante(**data.model_dump())
    session.add(variant)
    session.commit()
    invalidate_catalog()
    emit_events([stock_event(variant), catalog_event()])
    logger.info("Variante registrada")
    return variant


def _read_variant(session: Session, predicate, available_only: bool) -> Variante:
    statement = select(Variante).where(predicate)
    if available_only:
        statement = statement.where(
            Variante.activo.is_(True), Variante.stock > 0,
            Variante.producto.has(Producto.activo.is_(True)),
        )
    variant = session.scalar(statement.execution_options(populate_existing=True))
    if variant is None:
        raise ResourceNotFoundError("La variante no existe")
    return variant


def get_variant(session: Session, variant_id: int, *, available_only: bool = False) -> Variante:
    return _read_variant(session, Variante.id == variant_id, available_only)


def get_variant_by_sku(session: Session, sku: str, *, available_only: bool = False) -> Variante:
    return _read_variant(session, Variante.sku == sku, available_only)


def deactivate_variant(session: Session, variant_id: int) -> Variante:
    variant = session.scalar(
        select(Variante).where(Variante.id == variant_id).with_for_update()
    )
    if variant is None:
        raise ResourceNotFoundError("La variante no existe")
    if variant.activo:
        variant.activo = False
        session.commit()
        invalidate_catalog()
        emit_events([catalog_event()])
        logger.info("Variante desactivada")
    return variant


def change_variant_stock(session: Session, variant_id: int, quantity: int) -> Variante:
    variant = session.scalar(
        select(Variante)
        .where(Variante.id == variant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if variant is None:
        raise ResourceNotFoundError("La variante no existe")
    new_stock = variant.stock + quantity
    if new_stock < 0:
        raise ResourceConflictError("El ajuste dejaría el stock por debajo de cero")
    if new_stock > 2147483647:
        raise ResourceConflictError("El stock resultante supera el máximo permitido")
    variant.stock = new_stock
    session.commit()
    invalidate_catalog()
    emit_events([stock_event(variant), catalog_event()])
    logger.info("Stock de variante actualizado")
    return variant


def reactivate_variant(session: Session, variant_id: int) -> Variante:
    variant = session.scalar(
        select(Variante).where(Variante.id == variant_id).with_for_update()
        .execution_options(populate_existing=True)
    )
    if variant is None:
        raise ResourceNotFoundError("La variante no existe")
    if not variant.activo:
        variant.activo = True
        session.commit()
        invalidate_catalog()
        emit_events([catalog_event()])
        logger.info("Variante reactivada")
    return variant
