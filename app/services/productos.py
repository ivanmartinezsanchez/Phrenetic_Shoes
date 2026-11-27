import logging

from sqlalchemy.orm import Session

from app.modelos import Producto
from app.schemas.producto import ProductoCreate

logger = logging.getLogger("phrenetic")


def create_product(session: Session, data: ProductoCreate) -> Producto:
    product = Producto(**data.model_dump())
    session.add(product)
    session.commit()
    logger.info("Modelo de calzado registrado")
    return product
