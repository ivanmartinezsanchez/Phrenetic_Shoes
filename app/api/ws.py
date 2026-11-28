"""Canal autenticado de avisos; no acepta mutaciones ni tokens en la URL."""

import asyncio
from contextlib import suppress
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import get_jwt_settings
from app.config.settings import EventSettings, JWTSettings
from app.services.events import (
    authenticate_events, get_event_bus, get_event_session_factory,
    get_event_settings, visible_event,
)
from app.utils.tokens import InvalidAccessTokenError

router = APIRouter()


class AuthenticationMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    tipo: Literal["autenticar"]
    token: SecretStr


class ClientMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    tipo: Literal["ping"]


@router.websocket("/ws/eventos")
async def event_stream(
    websocket: WebSocket,
    settings: Annotated[EventSettings, Depends(get_event_settings)],
    jwt_settings: Annotated[JWTSettings, Depends(get_jwt_settings)],
    session_factory=Depends(get_event_session_factory),
    bus=Depends(get_event_bus),
):
    if (not settings.WS_ENABLED or websocket.query_params
            or websocket.headers.get("origin") not in settings.WS_ALLOWED_ORIGINS):
        await websocket.close(code=1008)
        return
    # Contador por aplicación/proceso, no compartido entre workers.
    count = getattr(websocket.app.state, "event_connections", 0)
    if count >= settings.WS_MAX_CONNECTIONS:
        await websocket.close(code=1013)
        return
    websocket.app.state.event_connections = count + 1
    receiver = None
    async def send(data):
        await asyncio.wait_for(websocket.send_json(data), timeout=settings.WS_SEND_TIMEOUT_SECONDS)
    async def identity(token):
        return await run_in_threadpool(authenticate_events, token, jwt_settings, session_factory)
    try:
        await websocket.accept()
        try:
            raw = await asyncio.wait_for(websocket.receive_text(), timeout=settings.WS_AUTH_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            await websocket.close(code=1008)
            return
        if len(raw.encode("utf-8")) > 4096:
            await websocket.close(code=1009)
            return
        message = AuthenticationMessage.model_validate_json(raw)
        token = message.token.get_secret_value()
        account = await identity(token)
        async with bus.subscribe() as subscription:
            await send({"tipo": "conexion.lista", "recuperar_estado": True})
            receiver = asyncio.create_task(websocket.receive_text())
            last_check = monotonic()
            while True:
                if receiver.done():
                    raw = receiver.result()
                    if len(raw.encode("utf-8")) > 4096:
                        await websocket.close(code=1009)
                        return
                    ClientMessage.model_validate_json(raw)
                    if await identity(token) != account:
                        raise InvalidAccessTokenError("La cuenta ha cambiado")
                    await send({"tipo": "pong"})
                    receiver = asyncio.create_task(websocket.receive_text())
                event = await subscription.receive(timeout=min(0.1, settings.WS_RECHECK_SECONDS))
                if event is not None or monotonic() - last_check >= settings.WS_RECHECK_SECONDS:
                    if await identity(token) != account:
                        raise InvalidAccessTokenError("La cuenta ha cambiado")
                    last_check = monotonic()
                if event is not None:
                    data = visible_event(event, account)
                    if data is not None:
                        await send(data)
    except WebSocketDisconnect:
        pass
    except (InvalidAccessTokenError, ValidationError, ValueError, KeyError):
        with suppress(RuntimeError, WebSocketDisconnect):
            await websocket.close(code=1008)
    except SQLAlchemyError:
        with suppress(RuntimeError, WebSocketDisconnect):
            await websocket.close(code=1011)
    except (RedisError, asyncio.TimeoutError):
        with suppress(RuntimeError, WebSocketDisconnect):
            await websocket.close(code=1013)
    finally:
        if receiver is not None:
            receiver.cancel()
            with suppress(asyncio.CancelledError, WebSocketDisconnect, KeyError, RuntimeError):
                await receiver
        websocket.app.state.event_connections -= 1
