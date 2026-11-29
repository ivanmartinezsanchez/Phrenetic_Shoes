import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modelos import Cliente
from app.schemas.cliente import ClienteCreate, ClientePage
from app.utils.exceptions import ResourceNotFoundError

logger = logging.getLogger("phrenetic")


def create_client(session: Session, data: ClienteCreate) -> Cliente:
    client = Cliente(**data.model_dump())
    session.add(client)
    session.commit()
    logger.info("Cliente registrado")
    return client

def list_clients(
    session: Session,
    limit: int,
    offset: int,
    activo: bool | None,
) -> ClientePage:
    statement = select(Cliente)
    if activo is not None:
        statement = statement.where(Cliente.activo.is_(activo))
    total = session.execute(
        select(func.count()).select_from(statement.subquery())
    ).scalar_one()
    clients = session.scalars(
        statement.order_by(Cliente.id).limit(limit).offset(offset)
    ).all()
    return ClientePage(items=clients, total=total, limit=limit, offset=offset)


def get_client(session: Session, client_id: int) -> Cliente:
    client = session.get(Cliente, client_id)
    if client is None:
        raise ResourceNotFoundError("El cliente no existe")
    return client

def update_client(
    session: Session, client_id: int, data: ClienteCreate
) -> Cliente:
    client = get_client(session, client_id)
    client.nombre = data.nombre
    client.email = data.email
    client.telefono = data.telefono
    session.commit()
    logger.info("Cliente actualizado")
    return client


def deactivate_client(session: Session, client_id: int) -> Cliente:
    client = get_client(session, client_id)
    if client.activo:
        client.activo = False
        session.commit()
        logger.info("Cliente desactivado")
    return client


def reactivate_client(session: Session, client_id: int) -> Cliente:
    client = get_client(session, client_id)
    if not client.activo:
        client.activo = True
        session.commit()
        logger.info("Cliente reactivado")
    return client
