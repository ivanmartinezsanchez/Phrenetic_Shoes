from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, require_staff, require_admin
from app.modelos import Cliente
from app.schemas.cliente import ClienteCreate, ClientePage, ClienteRead
from app.services.clientes import (
    create_client,
    permanently_delete_client,
    deactivate_client,
    reactivate_client,
    get_client,
    list_clients,
    update_client,
)

router = APIRouter(
    prefix="/clientes", tags=["Clientes"], dependencies=[Depends(require_staff)],
    responses={401: {"description": "Se requiere una sesión válida."},
               403: {"description": "Solo administradores y operadores."}},
)


@router.post(
    "",
    response_model=ClienteRead,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un cliente",
    description="Guarda un cliente activo con correo único y teléfono opcional.",
    responses={
        409: {"description": "El correo ya está registrado."},
        500: {"description": "Error interno del servidor."},
    },
)
def register_client(
    data: ClienteCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Cliente:
    return create_client(session, data)

@router.get(
    "",
    response_model=ClientePage,
    summary="Consultar clientes por páginas",
    description=(
        "Incluye activos e inactivos por defecto, ordenados por ID. "
        "El filtro activo se aplica también al total de coincidencias."
    ),
)
def read_clients(
    session: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=9223372036854775807)] = 0,
    activo: bool | None = None,
) -> ClientePage:
    return list_clients(session, limit, offset, activo)


@router.get(
    "/{cliente_id}",
    response_model=ClienteRead,
    summary="Consultar un cliente",
    description="Devuelve el cliente por ID, incluido su estado activo o inactivo.",
    responses={404: {"description": "El cliente no existe."}},
)
def read_client(
    cliente_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Cliente:
    return get_client(session, cliente_id)

@router.put(
    "/{cliente_id}",
    response_model=ClienteRead,
    summary="Actualizar los datos de un cliente",
    description=(
        "Sustituye nombre, correo y teléfono. Nombre y correo son obligatorios. "
        "Omitir teléfono lo deja vacío. El servidor controla el ID y el estado activo."
    ),
    responses={
        404: {"description": "El cliente no existe."},
        409: {"description": "El correo ya está registrado por otro cliente."},
    },
)
def replace_client(
    cliente_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    data: ClienteCreate,
    session: Annotated[Session, Depends(get_db)],
) -> Cliente:
    return update_client(session, cliente_id, data)


@router.delete(
    "/{cliente_id}",
    response_model=ClienteRead,
    summary="Desactivar un cliente",
    description=(
        "Realiza una baja lógica mediante activo=false y conserva el historial. "
        "Repetir la operación devuelve el cliente ya inactivo."
    ),
    responses={404: {"description": "El cliente no existe."}},
)
def disable_client(
    cliente_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Cliente:
    return deactivate_client(session, cliente_id)


@router.post(
    "/{cliente_id}/reactivar",
    response_model=ClienteRead,
    summary="Reactivar un cliente",
    description=(
        "Restablece activo=true conservando sus datos y pedidos. "
        "Repetir la operación devuelve el cliente ya activo. "
        "Una cuenta vinculada podrá acceder si también sigue habilitada."
    ),
    responses={404: {"description": "El cliente no existe."}},
)
def enable_client(
    cliente_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
) -> Cliente:
    return reactivate_client(session, cliente_id)


@router.delete(
    "/{cliente_id}/definitivo",
    summary="Borrar definitivamente un cliente y todos sus pedidos",
    description=("Solo administradores y confirmacion=true. Elimina la cuenta cliente vinculada, pedidos, detalles y avisos. "
                 "Devuelve stock de pedidos pendientes, sin devolver completados ni cancelados. "
                 "Bloquea si hay un aviso en envío. Conserva administradores y operadores. No se puede deshacer."),
    responses={403: {"description": "Solo administradores"},
               404: {"description": "Cliente inexistente"},
               409: {"description": "Envío en curso o devolución excesiva"}},
)
def delete_client_permanently(
    cliente_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    session: Annotated[Session, Depends(get_db)],
    admin: Annotated[object, Depends(require_admin)],
    confirmacion: Annotated[bool, Query()] = False,
) -> dict[str, int]:
    if not confirmacion:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="Confirma el borrado definitivo")
    return permanently_delete_client(session, cliente_id)
