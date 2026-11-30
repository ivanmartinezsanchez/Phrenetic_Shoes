"""Avisos temporales tras commit. Redis Pub/Sub comparte la difusión entre procesos."""

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from redis.asyncio import Redis as AsyncRedis
from redis.asyncio.retry import Retry as AsyncRetry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.config.settings import CacheSettings, EventSettings
from app.db.session import get_session_factory
from app.modelos import Usuario
from app.services.cache import create_redis_client
from app.utils.tokens import InvalidAccessTokenError, decode_access_token

logger = logging.getLogger("phrenetic")


class DomainEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[0-9a-f]{32}$")
    fecha: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    tipo: Literal["catalogo.actualizado", "stock.actualizado", "pedido.creado", "pedido.estado_actualizado"]
    variante_id: int | None = Field(default=None, gt=0)
    stock: int | None = Field(default=None, ge=0)
    pedido_id: int | None = Field(default=None, gt=0)
    cliente_id: int | None = Field(default=None, gt=0)
    estado: Literal["pendiente", "completado", "cancelado"] | None = None


def catalog_event() -> DomainEvent:
    return DomainEvent(tipo="catalogo.actualizado")


def stock_event(variant) -> DomainEvent:
    return DomainEvent(tipo="stock.actualizado", variante_id=variant.id, stock=variant.stock)


def order_event(order, *, created=False) -> DomainEvent:
    return DomainEvent(tipo="pedido.creado" if created else "pedido.estado_actualizado",
                       pedido_id=order.id, cliente_id=order.cliente_id, estado=order.estado)


@dataclass(frozen=True)
class EventIdentity:
    user_id: int
    role: str
    customer_id: int | None


def authenticate_events(token, jwt_settings, session_factory) -> EventIdentity:
    user_id = decode_access_token(token, settings=jwt_settings)
    with session_factory() as session:
        user = session.scalar(select(Usuario).where(Usuario.id == user_id)
            .options(joinedload(Usuario.cliente)).execution_options(populate_existing=True))
        from app.services.mfa import account_available
        from app.config.settings import MFASettings
        from app.utils.tokens import has_mfa_proof
        if not account_available(user) or user.rol not in {"admin", "operador", "cliente"}:
            raise InvalidAccessTokenError("Sesión no válida")
        if user.rol == "cliente" and (user.cliente is None or not user.cliente.activo):
            raise InvalidAccessTokenError("Sesión no válida")
        if user.rol=='admin' and MFASettings().MFA_REQUIRED and not has_mfa_proof(token,settings=jwt_settings):
            raise InvalidAccessTokenError("Sesión no válida")
        return EventIdentity(user.id, user.rol, user.cliente_id)


def visible_event(event: DomainEvent, identity: EventIdentity) -> dict | None:
    data = {"id": event.id, "fecha": event.fecha.isoformat(), "tipo": event.tipo}
    staff = identity.role in {"admin", "operador"}
    if event.tipo == "catalogo.actualizado":
        return data
    if event.tipo == "stock.actualizado":
        if not staff or event.variante_id is None or event.stock is None:
            return None
        return {**data, "variante_id": event.variante_id, "stock": event.stock}
    if event.pedido_id is None or event.cliente_id is None or event.estado is None:
        return None
    if not staff and identity.customer_id != event.cliente_id:
        return None
    return {**data, "pedido_id": event.pedido_id, "estado": event.estado}


def get_event_settings() -> EventSettings:
    return EventSettings()


def get_event_session_factory():
    return get_session_factory()


def event_channel(settings: CacheSettings) -> str:
    return settings.CACHE_NAMESPACE + ":events:v1"


@lru_cache(maxsize=1)
def get_event_publisher():
    if not EventSettings().WS_ENABLED:
        return None
    settings = CacheSettings()
    client = create_redis_client(settings.model_copy(update={"CACHE_ENABLED": True}))
    return client, event_channel(settings)


def emit_events(events: list[DomainEvent]) -> None:
    publisher = get_event_publisher()
    if publisher is None:
        return
    client, channel = publisher
    try:
        for event in events:
            client.publish(channel, event.model_dump_json())
    except RedisError:
        # Ya se confirmó PostgreSQL; no inducir al usuario a repetir la operación.
        logger.warning("No se pudieron publicar avisos; recuperar estado mediante la API")


def close_event_publisher() -> None:
    if get_event_publisher.cache_info().currsize:
        publisher = get_event_publisher()
        if publisher is not None:
            publisher[0].close()
    get_event_publisher.cache_clear()


class RedisSubscription:
    def __init__(self, pubsub):
        self.pubsub = pubsub

    async def receive(self, timeout=0.1):
        message = await self.pubsub.get_message(ignore_subscribe_messages=True, timeout=timeout)
        if message is None or message["type"] != "message":
            return None
        try:
            return DomainEvent.model_validate_json(message["data"])
        except (ValidationError, ValueError, TypeError):
            logger.warning("Aviso interno inválido descartado")
            return None


class RedisEventBus:
    @asynccontextmanager
    async def subscribe(self):
        settings = CacheSettings()
        client = AsyncRedis.from_url(
            settings.CACHE_REDIS_URL.get_secret_value(), decode_responses=True,
            socket_connect_timeout=settings.CACHE_TIMEOUT_SECONDS,
            socket_timeout=max(settings.CACHE_TIMEOUT_SECONDS, 0.2),
            retry=AsyncRetry(NoBackoff(), 0), max_connections=1, protocol=2,
        )
        try:
            async with client.pubsub() as pubsub:
                await pubsub.subscribe(event_channel(settings))
                # Confirmar la suscripción antes de anunciar que la conexión está lista.
                acknowledgement = await pubsub.get_message(ignore_subscribe_messages=False, timeout=0.1)
                if acknowledgement is None or acknowledgement["type"] != "subscribe":
                    raise RedisError("Suscripción no confirmada")
                yield RedisSubscription(pubsub)
        finally:
            await client.aclose()


def get_event_bus():
    return RedisEventBus()
