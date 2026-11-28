from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.modelos import Variante
from app.schemas.variante import VarianteCreate, VarianteRead
from app.services.variantes import create_variant

router = APIRouter(prefix="/variantes", tags=["Variantes"])


@router.post(
    "",
    response_model=VarianteRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una variante con SKU automático",
    description=(
        "Requiere un modelo activo con código SKU acordado. Tallas 36–40 y colores "
        "verde, amarillo o rojo. Stock entero no negativo, por defecto cero. "
        "PostgreSQL genera el SKU; no se admite enviarlo ni indicar activo."
    ),
    responses={
        404: {"description": "El modelo de calzado no existe."},
        409: {"description": "Variante o SKU duplicado, modelo inactivo o sin código SKU."},
        422: {"description": "Datos inválidos o campos adicionales."},
    },
)
def register_variant(
    data: VarianteCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Variante:
    return create_variant(session, data)
