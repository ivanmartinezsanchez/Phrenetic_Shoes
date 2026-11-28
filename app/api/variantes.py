from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.modelos import Variante
from app.schemas.variante import (
    AjusteStockCreate, ReposicionCreate, VarianteCreate, VarianteRead,
)
from app.services.variantes import (
    change_variant_stock, create_variant, deactivate_variant, get_variant, get_variant_by_sku,
)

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


@router.get(
    "/sku/{sku}",
    response_model=VarianteRead,
    summary="Consultar una variante por SKU",
    description="Busca el SKU exacto, incluidas sus mayúsculas. Incluye variantes inactivas.",
    responses={404: {"description": "La variante no existe."}},
)
def read_variant_by_sku(
    sku: Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[^\x00]+$")],
    session: Annotated[Session, Depends(get_db)],
) -> Variante:
    return get_variant_by_sku(session, sku)


@router.get(
    "/{variante_id}",
    response_model=VarianteRead,
    summary="Consultar una variante por ID",
    description="Devuelve identidad, stock y estado, incluso si está desactivada.",
    responses={404: {"description": "La variante no existe."}},
)
def read_variant(
    variante_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Variante:
    return get_variant(session, variante_id)


@router.delete(
    "/{variante_id}",
    response_model=VarianteRead,
    summary="Desactivar una variante",
    description=(
        "Baja lógica con activo=false. Conserva SKU, modelo, talla, color, stock y ventas. "
        "Repetir la operación devuelve la variante ya inactiva."
    ),
    responses={404: {"description": "La variante no existe."}},
)
def disable_variant(
    variante_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Variante:
    return deactivate_variant(session, variante_id)


@router.post(
    "/{variante_id}/reposiciones",
    response_model=VarianteRead,
    summary="Reponer existencias de una variante",
    description=(
        "Suma una cantidad entera positiva al stock actual. Permite variantes inactivas "
        "sin reactivarlas. Cada petición válida suma de nuevo; no es idempotente."
    ),
    responses={
        404: {"description": "La variante no existe."},
        409: {"description": "El stock resultante supera el máximo permitido."},
    },
)
def replenish_variant(
    variante_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    data: ReposicionCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Variante:
    return change_variant_stock(session, variante_id, data.cantidad)


@router.post(
    "/{variante_id}/ajustes",
    response_model=VarianteRead,
    summary="Ajustar existencias de una variante",
    description=(
        "Suma una cantidad entera con signo, distinta de cero, al stock actual. "
        "Una cantidad negativa resta unidades. Rechaza resultados negativos o fuera "
        "de rango. Mantiene el estado activo y no es idempotente."
    ),
    responses={
        404: {"description": "La variante no existe."},
        409: {"description": "El stock resultante queda fuera del rango permitido."},
    },
)
def adjust_variant_stock(
    variante_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    data: AjusteStockCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Variante:
    return change_variant_stock(session, variante_id, data.cantidad)
