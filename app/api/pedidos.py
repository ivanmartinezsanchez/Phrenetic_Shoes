from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_db, require_staff
from app.modelos import Pedido, Usuario
from app.schemas.pedido import PedidoConsulta, PedidoCreate, PedidoPage, PedidoRead
from app.services.pedidos import cancel_order, complete_order, create_order, export_orders_csv, get_order, list_orders

router = APIRouter(prefix="/pedidos", tags=["Pedidos"], responses={
    401: {"description": "Se requiere una sesión válida y una cuenta activa."},
    403: {"description": "El rol o el ámbito solicitado no permite esta operación."},
})


@router.post(
    "",
    response_model=PedidoRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un pedido y descontar existencias",
    description=(
        "Requiere sesión; un cliente solo puede crear pedidos para sí mismo. Exige cliente y catálogo activos. Agrupa variantes repetidas y copia los precios "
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
    user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Pedido:
    customer_id = _authorized_customer(user, data.cliente_id)
    return create_order(session, data.model_copy(update={"cliente_id": customer_id}))


@router.get(
    "",
    response_model=PedidoPage,
    summary="Consultar pedidos por páginas",
    description=(
        "Requiere sesión; los clientes solo ven sus pedidos. Incluye todos los estados, ordenados por fecha e ID descendentes. "
        "Muestra cliente y variantes actuales e importes calculados con el precio "
        "histórico de cada detalle. Filtra por cliente, estado y fechas ISO 8601 con "
        "zona horaria. Los extremos del rango son inclusivos. total cuenta solo "
        "las coincidencias antes de paginar."
    ),
)
def read_orders(
    user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=9223372036854775807)] = 0,
    cliente_id: Annotated[int | None, Query(gt=0, le=9223372036854775807)] = None,
    estado: Literal["pendiente", "completado", "cancelado"] | None = None,
    desde: AwareDatetime | None = None,
    hasta: AwareDatetime | None = None,
) -> PedidoPage:
    cliente_id = _authorized_customer(user, cliente_id)
    _validate_date_range(desde, hasta)
    return list_orders(session, limit, offset, cliente_id, estado, desde, hasta)


@router.get(
    "/exportar.csv",
    response_class=Response,
    summary="Exportar pedidos a CSV",
    description=(
        "Requiere sesión; los clientes solo exportan sus pedidos. Descarga pedidos.csv con una fila por pedido y total histórico. Exporta todas "
        "las coincidencias de los filtros, sin paginación. UTF-8 con BOM, separador coma "
        "y decimales con punto. Protege nombres interpretables como fórmulas."
    ),
    responses={200: {"description": "Archivo pedidos.csv, incluido encabezado si no hay coincidencias.",
                     "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}}}},
)
def download_orders_csv(
    user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
    cliente_id: Annotated[int | None, Query(gt=0, le=9223372036854775807)] = None,
    estado: Literal["pendiente", "completado", "cancelado"] | None = None,
    desde: AwareDatetime | None = None,
    hasta: AwareDatetime | None = None,
) -> Response:
    cliente_id = _authorized_customer(user, cliente_id)
    _validate_date_range(desde, hasta)
    return Response(
        content=export_orders_csv(session, cliente_id, estado, desde, hasta),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="pedidos.csv"',
                 "Cache-Control": "no-store"},
    )


@router.get(
    "/{pedido_id}",
    response_model=PedidoConsulta,
    summary="Consultar un pedido con sus detalles",
    description=(
        "Requiere sesión; consultar un pedido ajeno con rol cliente devuelve 404. Incluye cliente, variantes, cantidades, precios históricos, subtotales y total. "
        "Consultar no modifica el pedido ni las existencias."
    ),
    responses={404: {"description": "El pedido no existe."}},
)
def read_order(
    pedido_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    user: Annotated[Usuario, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Pedido:
    return get_order(session, pedido_id, cliente_id=_authorized_customer(user, None))


@router.post(
    "/{pedido_id}/completar",
    dependencies=[Depends(require_staff)],
    response_model=PedidoRead,
    summary="Completar un pedido pendiente",
    description=(
        "Solo administradores y operadores. Cambia únicamente de pendiente a completado. Conserva el stock ya descontado "
        "y los importes históricos. No requiere cuerpo. Repetir sobre un pedido "
        "completado o cancelado devuelve 409."
    ),
    responses={
        404: {"description": "El pedido no existe."},
        409: {"description": "El pedido no está pendiente."},
    },
)
def finish_order(
    pedido_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Pedido:
    return complete_order(session, pedido_id)


@router.post(
    "/{pedido_id}/cancelar",
    dependencies=[Depends(require_staff)],
    response_model=PedidoRead,
    summary="Cancelar un pedido pendiente y devolver existencias",
    description=(
        "Solo administradores y operadores. Cambia pendiente a cancelado y devuelve todas las unidades en una transacción. "
        "Conserva detalles e importes históricos. No requiere cuerpo. Repetir sobre "
        "cancelados o cancelar completados devuelve 409 sin modificar stock."
    ),
    responses={
        404: {"description": "El pedido no existe."},
        409: {"description": "El pedido no está pendiente o la devolución supera el stock máximo."},
    },
)
def void_order(
    pedido_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Pedido:
    return cancel_order(session, pedido_id)


def _validate_date_range(desde, hasta):
    if desde is not None and hasta is not None and desde > hasta:
        raise RequestValidationError([{
            "loc": ("query", "hasta"), "msg": "El fin es anterior al inicio",
            "type": "value_error",
        }])


def _authorized_customer(user: Usuario, requested: int | None) -> int | None:
    """La identidad autenticada fija el ámbito; los filtros no pueden ampliarlo."""
    if user.rol != "cliente":
        return requested
    if user.cliente_id is None or (requested is not None and requested != user.cliente_id):
        raise HTTPException(status_code=403, detail="Solo puedes acceder a tus propios pedidos")
    return user.cliente_id
