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
