import logging

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modelos import Cliente, Pedido, DetallePedido, Variante, Usuario, Notificacion, DesafioMFA
from app.schemas.cliente import ClienteCreate, ClientePage
from app.utils.exceptions import ResourceNotFoundError, ResourceConflictError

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


def permanently_delete_client(session: Session, client_id: int, *, expired_user_id: int | None = None) -> dict:
    """Una transacción: devolver reservas pendientes y eliminar dependencias."""
    from app.services.cache import invalidate_catalog
    from app.services.events import emit_events, catalog_event, stock_event

    client = session.scalar(select(Cliente).where(Cliente.id == client_id)
                            .with_for_update().execution_options(populate_existing=True))
    if client is None:
        raise ResourceNotFoundError("El cliente no existe")
    account = session.scalar(select(Usuario).where(Usuario.cliente_id == client_id)
                             .with_for_update().execution_options(populate_existing=True))
    if account is not None and account.rol != "cliente":
        raise ResourceConflictError("No se puede borrar una cuenta de personal desde Clientes")
    if expired_user_id is not None:
        current = session.scalar(select(func.clock_timestamp()))
        if (account is None or account.id != expired_user_id
                or account.fecha_expiracion is None or account.fecha_expiracion > current):
            raise ResourceConflictError("La cuenta ya no es una temporal vencida")
    account_ids = [account.id] if account is not None else []
    orders = list(session.scalars(select(Pedido).where(Pedido.cliente_id == client_id)
                  .order_by(Pedido.id).with_for_update().execution_options(populate_existing=True)))
    ids = [order.id for order in orders]
    notices = list(session.scalars(select(Notificacion).where(Notificacion.pedido_id.in_(ids))
                   .order_by(Notificacion.id).with_for_update().execution_options(populate_existing=True)))
    # Una reserva vigente se respeta. Para limpieza temporal, una reserva ya
    # vencida no puede impedir permanentemente la eliminación tras caer un worker.
    current = session.scalar(select(func.clock_timestamp())) if expired_user_id is not None else None
    if any(notice.estado == "enviando" and (current is None or notice.reserva_hasta is None
           or notice.reserva_hasta > current) for notice in notices):
        raise ResourceConflictError("Hay un aviso en envío. Espera antes de borrar")
    pending_ids = [order.id for order in orders if order.estado == "pendiente"]
    quantities = dict(session.execute(select(DetallePedido.variante_id, func.sum(DetallePedido.cantidad))
                      .where(DetallePedido.pedido_id.in_(pending_ids)).group_by(DetallePedido.variante_id)).all())
    variants = list(session.scalars(select(Variante).where(Variante.id.in_(quantities))
                    .order_by(Variante.id).with_for_update().execution_options(populate_existing=True)))
    for variant in variants:
        if variant.stock + quantities[variant.id] > 2147483647:
            raise ResourceConflictError("La devolución supera el stock máximo permitido")
    for variant in variants:
        variant.stock += quantities[variant.id]
    # Mantener RESTRICT en PostgreSQL: solo esta operación elimina en orden explícito.
    for model, condition in (
        (Notificacion, Notificacion.pedido_id.in_(ids)),
        (DetallePedido, DetallePedido.pedido_id.in_(ids)),
        (Pedido, Pedido.id.in_(ids)),
        (DesafioMFA, DesafioMFA.usuario_id.in_(account_ids)),
        (Usuario, Usuario.id.in_(account_ids) & (Usuario.rol == "cliente")),
        (Cliente, Cliente.id == client_id),
    ):
        session.execute(delete(model).where(condition).execution_options(synchronize_session=False))
    session.commit()
    invalidate_catalog()
    emit_events([*[stock_event(variant) for variant in variants], catalog_event()])
    logger.info("Cliente y pedidos eliminados definitivamente")
    return {"id": client_id, "pedidos_eliminados": len(ids)}
