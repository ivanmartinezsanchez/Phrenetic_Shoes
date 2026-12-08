"""Borrado acotado de cuentas temporales vencidas; las permanentes se excluyen."""
import asyncio
import logging
from sqlalchemy import delete,func,select,text
from app.modelos import Usuario,DesafioMFA
from app.services.clientes import permanently_delete_client
from app.utils.exceptions import ResourceConflictError,ResourceNotFoundError

logger=logging.getLogger("phrenetic")


def expired_ids(session,limit):
    if not 1<=limit<=1000:raise ValueError("Lote fuera de rango")
    return list(session.scalars(select(Usuario.id).where(
        Usuario.fecha_expiracion.is_not(None),
        Usuario.fecha_expiracion<=func.clock_timestamp())
        .order_by(Usuario.fecha_expiracion,Usuario.id).limit(limit)))


def purge_account(session,user_id):
    """Revalidar bajo bloqueo; nunca borrar usando solo un candidato antiguo."""
    session.execute(text("SET LOCAL lock_timeout='2s'"))
    session.execute(text("SET LOCAL statement_timeout='10s'"))
    candidate=session.get(Usuario,user_id)
    if candidate is None:return False
    customer_id=candidate.cliente_id
    if customer_id is not None:
        # Mismo orden de bloqueo del borrado manual: cliente -> cuenta -> pedidos.
        permanently_delete_client(session,customer_id,expired_user_id=user_id)
        return True
    account=session.scalar(select(Usuario).where(Usuario.id==user_id)
        .with_for_update().execution_options(populate_existing=True))
    current=session.scalar(select(func.clock_timestamp()))
    if (account is None or account.cliente_id is not None
            or account.fecha_expiracion is None or account.fecha_expiracion>current):
        session.rollback();return False
    session.execute(delete(DesafioMFA).where(DesafioMFA.usuario_id==user_id))
    session.delete(account)
    session.commit()
    return True


def cleanup_once(factory,limit=100,*,stop=None):
    with factory() as session:ids=expired_ids(session,limit)
    result={'removed':0,'deferred':0,'failed':0}
    for user_id in ids:
        if stop is not None and stop.is_set():break
        with factory() as session:
            try:
                removed=purge_account(session,user_id)
                result['removed' if removed else 'deferred']+=1
            except (ResourceConflictError,ResourceNotFoundError):
                session.rollback();result['deferred']+=1
            except Exception:
                session.rollback();result['failed']+=1
                logger.error("No se pudo limpiar una cuenta temporal; se reintentará")
    return result


async def cleanup_loop(stop,settings,factory):
    while not stop.is_set():
        try:
            result=await asyncio.to_thread(cleanup_once,factory,settings.CLEANUP_BATCH_SIZE,stop=stop)
            if any(result.values()):logger.info("Limpieza temporal: %s",result)
        except Exception:
            logger.error("Limpieza temporal no disponible; se reintentará")
        try:await asyncio.wait_for(stop.wait(),timeout=settings.CLEANUP_INTERVAL_SECONDS)
        except TimeoutError:pass
