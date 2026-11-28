import asyncio
import os
from contextlib import asynccontextmanager, contextmanager
from threading import Lock
from uuid import uuid4

import pytest
from fastapi import WebSocketDisconnect
from pydantic import ValidationError
from redis.exceptions import ConnectionError
from sqlalchemy.orm import Session

from app.config.settings import CacheSettings, EventSettings
from app.main import app
from app.modelos import Cliente, Usuario
from app.services import events
from app.utils.tokens import create_access_token

ORIGIN = "http://127.0.0.1:8011"


class MemoryBus:
    def __init__(self):
        self.listeners = []
        self.lock = Lock()

    @asynccontextmanager
    async def subscribe(self):
        listener = (asyncio.get_running_loop(), asyncio.Queue(maxsize=100))
        with self.lock:
            self.listeners.append(listener)
        class Subscription:
            async def receive(self, timeout=0.1):
                try:
                    return await asyncio.wait_for(listener[1].get(), timeout=timeout)
                except asyncio.TimeoutError:
                    return None
        try:
            yield Subscription()
        finally:
            with self.lock:
                self.listeners.remove(listener)

    def publish_many(self, messages):
        with self.lock:
            listeners = list(self.listeners)
        for message in messages:
            for loop, queue in listeners:
                loop.call_soon_threadsafe(queue.put_nowait, message)


@pytest.fixture
def ws_runtime(client, db_session, auth_runtime, monkeypatch):
    from app.services import productos, variantes, pedidos
    settings = EventSettings(_env_file=None, WS_ENABLED=True, WS_AUTH_TIMEOUT_SECONDS=0.1,
                             WS_RECHECK_SECONDS=0.1, WS_SEND_TIMEOUT_SECONDS=0.2)
    bus = MemoryBus()
    real = os.environ.get("PHRENETIC_TEST_REAL_REDIS") == "1"
    if real:
        redis_settings = CacheSettings(_env_file=None, CACHE_ENABLED=True,
            CACHE_REDIS_URL="redis://127.0.0.1:6380/0",
            TEST_CACHE_REDIS_URL="redis://127.0.0.1:6379/0",
            CACHE_NAMESPACE="phrenetic:ws-test:" + uuid4().hex)
        monkeypatch.setattr(events, "CacheSettings", lambda: redis_settings)
        monkeypatch.setenv("WS_ENABLED", "true")
        bus = events.RedisEventBus()
    else:
        for module in (productos, variantes, pedidos):
            monkeypatch.setattr(module, "emit_events", bus.publish_many)
    # La conexión exterior aísla los datos. Cada autenticación usa su propia
    # Session, como producción, sin compartir el estado ORM con la petición HTTP.
    test_connection = db_session.get_bind()
    @contextmanager
    def sessions():
        with Session(bind=test_connection, join_transaction_mode="rollback_only") as session:
            yield session
    overrides = {
        events.get_event_settings: lambda: settings,
        events.get_event_session_factory: lambda: sessions,
        events.get_event_bus: lambda: bus,
    }
    previous = {key: app.dependency_overrides.get(key) for key in overrides}
    app.dependency_overrides.update(overrides)
    try:
        yield settings, bus
    finally:
        events.close_event_publisher()
        for key, value in previous.items():
            if value is None:
                app.dependency_overrides.pop(key, None)
            else:
                app.dependency_overrides[key] = value


@pytest.fixture
def accounts(db_session):
    users = []
    for index, role in enumerate(("admin", "operador", "cliente", "cliente")):
        user = Usuario(nombre=f"Cuenta WS {index}", email=f"ws{index}@example.com",
                       password_hash="hash_ficticio_no_utilizable", rol=role)
        if role == "cliente":
            user.cliente = Cliente(nombre=f"Ficha {index}", email=f"ws.ficha{index}@example.com")
        db_session.add(user)
        users.append(user)
    db_session.commit()
    return users


def authenticate(socket, user, auth_runtime):
    socket.send_json({"tipo": "autenticar", "token": create_access_token(user.id, settings=auth_runtime[0])})
    assert socket.receive_json() == {"tipo": "conexion.lista", "recuperar_estado": True}


def publish(bus, messages):
    if isinstance(bus, MemoryBus):
        bus.publish_many(messages)
    else:
        events.emit_events(messages)


@pytest.mark.parametrize("origin", [None, "null", "http://evil.example", ORIGIN + "/", "https://127.0.0.1:8011"])
def test_ws_rejects_unapproved_origins(client, ws_runtime, origin):
    headers = {} if origin is None else {"Origin": origin}
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect("/ws/eventos", headers=headers):
            pass
    assert error.value.code == 1008


def test_ws_rejects_query_tokens(client, ws_runtime):
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect("/ws/eventos?token=ficticio", headers={"Origin": ORIGIN}):
            pass
    assert error.value.code == 1008


def test_ws_closes_when_initial_authentication_is_missing(client, ws_runtime):
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008
    assert app.state.event_connections == 0


@pytest.mark.parametrize("message", [
    {"tipo": "autenticar", "token": "invalido"},
    {"tipo": "stock.actualizado", "stock": 100},
    {"tipo": "autenticar", "token": "invalido", "rol": "admin"},
])
def test_ws_rejects_invalid_authentication(client, ws_runtime, message):
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        socket.send_json(message)
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008


@pytest.mark.parametrize("role_index", [0, 1, 2])
def test_ws_connects_all_roles_and_cleans_disconnects(client, ws_runtime, accounts, auth_runtime, role_index):
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        authenticate(socket, accounts[role_index], auth_runtime)
        socket.send_json({"tipo": "ping"})
        assert socket.receive_json() == {"tipo": "pong"}
    assert app.state.event_connections == 0
    if isinstance(ws_runtime[1], MemoryBus):
        assert ws_runtime[1].listeners == []


def test_ws_broadcasts_stock_to_two_staff_connections(client, ws_runtime, accounts, auth_runtime):
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as first:
        authenticate(first, accounts[0], auth_runtime)
        with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as second:
            authenticate(second, accounts[1], auth_runtime)
            event = events.DomainEvent(tipo="stock.actualizado", variante_id=1, stock=4)
            publish(ws_runtime[1], [event])
            a, b = first.receive_json(), second.receive_json()
            assert a == b
            assert a["stock"] == 4 and a["variante_id"] == 1


def test_ws_filters_other_customer_orders_and_stock(client, ws_runtime, accounts, auth_runtime):
    customer = accounts[2]
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        authenticate(socket, customer, auth_runtime)
        publish(ws_runtime[1], [
            events.DomainEvent(tipo="stock.actualizado", variante_id=1, stock=5),
            events.DomainEvent(tipo="pedido.creado", pedido_id=10, cliente_id=accounts[3].cliente_id, estado="pendiente"),
            events.DomainEvent(tipo="pedido.creado", pedido_id=11, cliente_id=customer.cliente_id, estado="pendiente"),
            events.catalog_event(),
        ])
        own = socket.receive_json()
        assert own["pedido_id"] == 11 and own["tipo"] == "pedido.creado"
        assert "cliente_id" not in own
        hint = socket.receive_json()
        assert hint["tipo"] == "catalogo.actualizado"
        assert set(hint) == {"id", "fecha", "tipo"}


@pytest.mark.parametrize("change", ["inactive", "customer_inactive", "role"])
def test_ws_rechecks_account_after_connection(client, ws_runtime, accounts, auth_runtime, db_session, change):
    user = accounts[2] if change == "customer_inactive" else accounts[0]
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        authenticate(socket, user, auth_runtime)
        if change == "inactive":
            user.activo = False
        elif change == "customer_inactive":
            user.cliente.activo = False
        else:
            user.rol = "operador"
        db_session.commit()
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008


def test_ws_refuses_client_publishing(client, ws_runtime, accounts, auth_runtime):
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        authenticate(socket, accounts[0], auth_runtime)
        socket.send_json({"tipo": "stock.actualizado", "stock": 999})
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008


def test_ws_connection_limit(client, ws_runtime, accounts, auth_runtime):
    ws_runtime[0].WS_MAX_CONNECTIONS = 1
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as first:
        authenticate(first, accounts[0], auth_runtime)
        with pytest.raises(WebSocketDisconnect) as error:
            with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}):
                pass
        assert error.value.code == 1013
    assert app.state.event_connections == 0


def test_ws_backend_failure_closes_connection(client, ws_runtime, accounts, auth_runtime):
    class BrokenBus:
        @asynccontextmanager
        async def subscribe(self):
            raise ConnectionError("private-redis-url")
            yield
    app.dependency_overrides[events.get_event_bus] = BrokenBus
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        socket.send_json({"tipo": "autenticar", "token": create_access_token(accounts[0].id, settings=auth_runtime[0])})
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1013


def test_emission_failure_after_commit_does_not_expose_credentials(monkeypatch, caplog):
    from unittest.mock import Mock
    client = Mock()
    client.publish.side_effect = ConnectionError("redis://user:secret-password@private")
    with monkeypatch.context() as patch:
        patch.setattr(events, "get_event_publisher", lambda: (client, "test"))
        events.emit_events([events.catalog_event()])
    assert "secret-password" not in caplog.text


@pytest.mark.parametrize("origins", [[], ["*"], ["null"], [ORIGIN + "/"], ["http://user:pass@localhost"], ["http://localhost:70000"]])
def test_event_settings_reject_invalid_origins(origins):
    with pytest.raises(ValidationError):
        EventSettings(_env_file=None, WS_ALLOWED_ORIGINS=origins)


def test_rejected_stock_mutation_emits_no_event(staff_client, ws_runtime, monkeypatch):
    from unittest.mock import Mock
    from app.services import variantes
    product = staff_client.post("/productos", json={"nombre": "CristianVarela", "precio": "49.90"}).json()
    variant = staff_client.post("/variantes", json={"producto_id": product["id"], "talla": "36", "color": "verde", "stock": 1}).json()
    emit = Mock()
    monkeypatch.setattr(variantes, "emit_events", emit)
    assert staff_client.post(f"/variantes/{variant['id']}/ajustes", json={"cantidad": -2}).status_code == 409
    emit.assert_not_called()


def test_commit_failure_emits_no_event(monkeypatch):
    from unittest.mock import Mock
    from app.services import productos
    from app.schemas.producto import ProductoCreate
    emit = Mock()
    monkeypatch.setattr(productos, "emit_events", emit)
    session = Mock()
    session.commit.side_effect = RuntimeError("commit rejected")
    with pytest.raises(RuntimeError):
        productos.create_product(session, ProductoCreate(nombre="CristianVarela", precio="49.90"))
    emit.assert_not_called()


@pytest.mark.parametrize("transition", ["cancelar", "completar"])
def test_confirmed_order_and_transition_emit_expected_events(staff_client, ws_runtime, accounts, auth_runtime, transition):
    product = staff_client.post("/productos", json={"nombre": "CristianVarela", "precio": "49.90"}).json()
    variant = staff_client.post("/variantes", json={"producto_id": product["id"], "talla": "36", "color": "verde", "stock": 5}).json()
    body = {"cliente_id": accounts[2].cliente_id, "lineas": [{"variante_id": variant["id"], "cantidad": 2}]}
    with staff_client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        authenticate(socket, accounts[0], auth_runtime)
        created = staff_client.post("/pedidos", json=body)
        assert created.status_code == 201
        received = [socket.receive_json() for _ in range(3)]
        assert [message["tipo"] for message in received] == ["stock.actualizado", "catalogo.actualizado", "pedido.creado"]
        assert received[0]["stock"] == 3
        order_id = created.json()["id"]
        assert staff_client.post(f"/pedidos/{order_id}/{transition}").status_code == 200
        received = [socket.receive_json() for _ in range(3 if transition == "cancelar" else 1)]
        if transition == "cancelar":
            assert received[0]["stock"] == 5
        assert received[-1]["tipo"] == "pedido.estado_actualizado"
        assert received[-1]["estado"] == ("cancelado" if transition == "cancelar" else "completado")


@pytest.mark.parametrize("case", ["expired", "unknown", "inactive", "inactive_customer"])
def test_ws_rejects_expired_or_unusable_accounts(client, ws_runtime, accounts, auth_runtime, db_session, case):
    from datetime import datetime, timezone
    import jwt
    user = accounts[2] if case == "inactive_customer" else accounts[0]
    if case == "inactive":
        user.activo = False
    if case == "inactive_customer":
        user.cliente.activo = False
    db_session.commit()
    token = create_access_token(9223372036854775807 if case == "unknown" else user.id, settings=auth_runtime[0])
    if case == "expired":
        now = int(datetime.now(timezone.utc).timestamp())
        token = jwt.encode({"sub": str(user.id), "iat": now-10, "exp": now-1}, auth_runtime[0].JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        socket.send_json({"tipo": "autenticar", "token": token})
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008


@pytest.mark.parametrize("authenticated", [False, True])
def test_ws_rejects_binary_messages_and_cleans_connections(client, ws_runtime, accounts, auth_runtime, authenticated):
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        if authenticated:
            authenticate(socket, accounts[0], auth_runtime)
        socket.send_bytes(b"binary is not accepted")
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008
    assert app.state.event_connections == 0


def test_ws_rejects_oversized_authentication_message(client, ws_runtime):
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        socket.send_text("x" * 4097)
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1009


def test_ws_is_disabled_by_default(client, auth_runtime):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}):
            pass


def test_ws_database_failure_closes_without_leaking_details(client, ws_runtime, accounts, auth_runtime, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    from app.api import ws
    def broken_identity(*args):
        raise SQLAlchemyError("private-database-details")
    monkeypatch.setattr(ws, "authenticate_events", broken_identity)
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        socket.send_json({"tipo": "autenticar", "token": create_access_token(accounts[0].id, settings=auth_runtime[0])})
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1011


def test_ws_closes_when_token_expires_during_connection(client, ws_runtime, accounts, auth_runtime):
    from datetime import datetime, timezone
    import jwt
    now = int(datetime.now(timezone.utc).timestamp())
    token = jwt.encode({"sub": str(accounts[0].id), "iat": now, "exp": now+2}, auth_runtime[0].JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        socket.send_json({"tipo": "autenticar", "token": token})
        assert socket.receive_json()["tipo"] == "conexion.lista"
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1008


def test_slow_sends_close_and_release_connections(client, ws_runtime, accounts, auth_runtime, monkeypatch):
    from app.api import ws
    async def slow_send(*args, **kwargs):
        await asyncio.sleep(1)
    monkeypatch.setattr(ws.WebSocket, "send_json", slow_send)
    ws_runtime[0].WS_SEND_TIMEOUT_SECONDS = 0.05
    with client.websocket_connect("/ws/eventos", headers={"Origin": ORIGIN}) as socket:
        socket.send_json({"tipo": "autenticar", "token": create_access_token(accounts[0].id, settings=auth_runtime[0])})
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 1013
    assert app.state.event_connections == 0
