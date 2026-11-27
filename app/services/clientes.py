import logging

from sqlalchemy.orm import Session

from app.modelos import Cliente
from app.schemas.cliente import ClienteCreate

logger = logging.getLogger("phrenetic")


def create_client(session: Session, data: ClienteCreate) -> Cliente:
    client = Cliente(**data.model_dump())
    session.add(client)
    session.commit()
    logger.info("Cliente registrado")
    return client
