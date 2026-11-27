from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.modelos import Cliente
from app.schemas.cliente import ClienteCreate, ClientePage, ClienteRead
from app.services.clientes import create_client, get_client, list_clients

router = APIRouter(prefix="/clientes", tags=["Clientes"])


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
