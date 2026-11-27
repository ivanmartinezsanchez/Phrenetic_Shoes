from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.modelos import Producto
from app.schemas.producto import ProductoCreate, ProductoRead
from app.services.productos import create_product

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
