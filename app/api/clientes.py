from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.modelos import Cliente
from app.schemas.cliente import ClienteCreate, ClienteRead
from app.services.clientes import create_client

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
