from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.modelos import Producto
from app.schemas.producto import (
    ProductoCatalogRead,
    ProductoCreate,
    ProductoPage,
    ProductoRead,
)
from app.services.productos import (
    create_product, deactivate_product, get_product, list_products, update_product,
)

router = APIRouter(prefix="/productos", tags=["Catálogo"])


@router.post(
    "",
    response_model=ProductoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un modelo de calzado",
    description=(
        "Crea un modelo activo con precio final en EUR y marca y descripción opcionales. "
        "El generador actual de SKU reconoce Varela, WaveSound y MonicaOsmo. "
        "Para crear variantes de otros nombres hay que ampliar su mapa de códigos."
    ),
    responses={
        422: {"description": "Datos obligatorios, precio o longitudes inválidos."},
        500: {"description": "Error interno del servidor."},
    },
)
def register_product(
    data: ProductoCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Producto:
    return create_product(session, data)

@router.get(
    "",
    response_model=ProductoPage,
    summary="Consultar y filtrar el catálogo por páginas",
    description=(
        "Incluye activos e inactivos por defecto. Los filtros de talla, color y "
        "disponibilidad se aplican a una misma variante y a las variantes devueltas. "
        "Un modelo sin variantes aparece cuando esos filtros se omiten."
    ),
)
def read_products(
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=9223372036854775807)] = 0,
    modelo: Annotated[
        str | None,
        Query(min_length=1, max_length=150, pattern=r"^[^\x00]+$"),
    ] = None,
    talla: Literal["36", "37", "38", "39", "40"] | None = None,
    color: Literal["verde", "amarillo", "rojo"] | None = None,
    disponible: bool | None = None,
    activo: bool | None = None,
) -> ProductoPage:
    return list_products(
        session, limit, offset, modelo, talla, color, disponible, activo
    )


@router.get(
    "/{producto_id}",
    response_model=ProductoCatalogRead,
    summary="Consultar un modelo y sus variantes",
    description="Incluye todas las variantes del modelo, con su stock y estado.",
    responses={404: {"description": "El modelo de calzado no existe."}},
)
def read_product(
    producto_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Producto:
    return get_product(session, producto_id)


@router.put(
    "/{producto_id}",
    response_model=ProductoRead,
    summary="Actualizar un modelo de calzado",
    description=(
        "Sustituye nombre, precio, marca y descripción. Nombre y precio son obligatorios. "
        "Omitir marca o descripción las deja vacías. Conserva el estado y los precios históricos. "
        "Renombrar un modelo con variantes produce 409 para proteger sus SKU."
    ),
    responses={
        404: {"description": "El modelo de calzado no existe."},
        409: {"description": "El modelo tiene variantes y no puede renombrarse."},
    },
)
def replace_product(
    producto_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    data: ProductoCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Producto:
    return update_product(session, producto_id, data)


@router.delete(
    "/{producto_id}",
    response_model=ProductoRead,
    summary="Desactivar un modelo de calzado",
    description=(
        "Realiza una baja lógica con activo=false y conserva variantes, stock e historial. "
        "Repetir la operación devuelve el modelo ya inactivo."
    ),
    responses={404: {"description": "El modelo de calzado no existe."}},
)
def disable_product(
    producto_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Producto:
    return deactivate_product(session, producto_id)
