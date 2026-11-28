import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos import Producto, Variante
from app.schemas.variante import VarianteCreate
from app.utils.exceptions import ResourceConflictError, ResourceNotFoundError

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
    if product.nombre.strip(" ").lower() not in {"varela", "wavesound", "monicaosmo"}:
        raise ResourceConflictError("El modelo necesita un código SKU acordado antes de crear variantes")
    variant = Variante(**data.model_dump())
    session.add(variant)
    session.commit()
    logger.info("Variante registrada")
    return variant


def get_variant(session: Session, variant_id: int) -> Variante:
    variant = session.get(Variante, variant_id)
    if variant is None:
        raise ResourceNotFoundError("La variante no existe")
    return variant


def get_variant_by_sku(session: Session, sku: str) -> Variante:
    variant = session.scalar(select(Variante).where(Variante.sku == sku))
    if variant is None:
        raise ResourceNotFoundError("La variante no existe")
    return variant


def deactivate_variant(session: Session, variant_id: int) -> Variante:
    variant = session.scalar(
        select(Variante).where(Variante.id == variant_id).with_for_update()
    )
    if variant is None:
        raise ResourceNotFoundError("La variante no existe")
    if variant.activo:
        variant.activo = False
        session.commit()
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
    logger.info("Stock de variante actualizado")
    return variant
