import logging

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, selectinload

from app.modelos import Producto, Variante
from app.schemas.producto import ProductoCreate, ProductoPage
from app.utils.exceptions import ResourceNotFoundError

logger = logging.getLogger("phrenetic")


def create_product(session: Session, data: ProductoCreate) -> Producto:
    product = Producto(**data.model_dump())
    session.add(product)
    session.commit()
    logger.info("Modelo de calzado registrado")
    return product

def list_products(
    session: Session,
    limit: int,
    offset: int,
    modelo: str | None,
    talla: str | None,
    color: str | None,
    disponible: bool | None,
    activo: bool | None,
) -> ProductoPage:
    statement = select(Producto)
    if modelo is not None:
        statement = statement.where(Producto.nombre.icontains(modelo, autoescape=True))
    if activo is not None:
        statement = statement.where(Producto.activo.is_(activo))

    variant_filters = []
    if talla is not None:
        variant_filters.append(Variante.talla == talla)
    if color is not None:
        variant_filters.append(Variante.color == color)
    if disponible is not None:
        available = and_(
            Variante.stock > 0,
            Variante.activo.is_(True),
            Variante.producto.has(Producto.activo.is_(True)),
        )
        variant_filters.append(available if disponible else ~available)

    relationship_path = Producto.variantes
    if variant_filters:
        statement = statement.where(Producto.variantes.any(and_(*variant_filters)))
        relationship_path = relationship_path.and_(*variant_filters)

    total = session.execute(
        select(func.count()).select_from(statement.subquery())
    ).scalar_one()
    products = session.scalars(
        statement
        .options(selectinload(relationship_path))
        .execution_options(populate_existing=True)
        .order_by(Producto.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return ProductoPage(items=products, total=total, limit=limit, offset=offset)


def get_product(session: Session, product_id: int) -> Producto:
    product = session.scalar(
        select(Producto)
        .where(Producto.id == product_id)
        .options(selectinload(Producto.variantes))
        .execution_options(populate_existing=True)
    )
    if product is None:
        raise ResourceNotFoundError("El modelo de calzado no existe")
    return product
