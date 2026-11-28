from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.modelos import Pedido
from app.schemas.pedido import PedidoCreate, PedidoRead
from app.services.pedidos import create_order

router = APIRouter(prefix="/pedidos", tags=["Pedidos"])


@router.post(
    "",
    response_model=PedidoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un pedido y descontar existencias",
    description=(
        "Exige cliente y catálogo activos. Agrupa variantes repetidas y copia los precios "
        "del servidor. Guarda pedido, detalles y stock en una sola transacción. "
        "Calcula subtotales y total en EUR con IVA incluido. Cada petición válida crea "
        "un nuevo pedido: no reintentar automáticamente si se pierde la respuesta."
    ),
    responses={
        404: {"description": "Cliente o variante inexistente."},
        409: {"description": "Stock insuficiente, catálogo o cliente inactivo o cantidad agrupada excesiva."},
        422: {"description": "Entrada inválida: enviar entre 1 y 1000 líneas con cantidades enteras positivas."},
    },
)
def register_order(
    data: PedidoCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Pedido:
    return create_order(session, data)
