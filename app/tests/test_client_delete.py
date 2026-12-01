"""Borrado destructivo, solo en phrenetic_test con rollback exterior."""
from decimal import Decimal
from uuid import uuid4
import pytest
from sqlalchemy import select
from app.modelos import Cliente, Producto, Variante, Pedido, DetallePedido, Usuario, Notificacion
from app.utils.tokens import create_access_token


@pytest.fixture
def deletion_data(db_session):
    customer = Cliente(nombre="Borrado ficticio", email=f"{uuid4()}@example.com")
    other = Cliente(nombre="Conservar", email=f"{uuid4()}@example.com")
    product = Producto(nombre="CristianVarela", precio=Decimal("49.90"))
    variant = Variante(producto=product, talla="36", color="verde", stock=10)
    db_session.add_all([customer, other, variant]); db_session.flush()
    orders = []
    for state in ("pendiente", "pendiente", "completado", "cancelado"):
        order = Pedido(cliente_id=customer.id, estado=state)
        order.detalles = [DetallePedido(variante_id=variant.id, cantidad=2, precio_unitario=Decimal("49.90"))]
        db_session.add(order); db_session.flush(); orders.append(order.id)
    untouched = Pedido(cliente_id=other.id)
    untouched.detalles = [DetallePedido(variante_id=variant.id, cantidad=1, precio_unitario=Decimal("49.90"))]
    db_session.add(untouched); db_session.commit()
    return customer.id, variant.id, orders, other.id, untouched.id


def test_delete_removes_only_target_history_and_restores_pending_stock(staff_client, db_session, deletion_data):
    cid, vid, orders, other, untouched = deletion_data
    notice = Notificacion(id=uuid4().hex, pedido_id=orders[0], tipo="pedido.registrado", payload={})
    db_session.add(notice); db_session.commit(); nid = notice.id
    response = staff_client.delete(f"/clientes/{cid}/definitivo?confirmacion=true")
    assert response.status_code == 200
    assert response.json() == {"id": cid, "pedidos_eliminados": 4}
    db_session.expire_all()
    assert db_session.get(Cliente, cid) is None
    assert not list(db_session.scalars(select(Pedido).where(Pedido.id.in_(orders))))
    assert not list(db_session.scalars(select(DetallePedido).where(DetallePedido.pedido_id.in_(orders))))
    assert db_session.get(Notificacion, nid) is None
    assert db_session.get(Variante, vid).stock == 14
    assert db_session.get(Cliente, other) is not None
    assert db_session.get(Pedido, untouched) is not None
    assert staff_client.delete(f"/clientes/{cid}/definitivo?confirmacion=true").status_code == 404
    db_session.expire_all()
    assert db_session.get(Variante, vid).stock == 14


@pytest.mark.parametrize("query", ["", "?confirmacion=false"])
def test_confirmation_required(staff_client, db_session, deletion_data, query):
    cid, vid, *_ = deletion_data
    assert staff_client.delete(f"/clientes/{cid}/definitivo{query}").status_code == 422
    db_session.expire_all()
    assert db_session.get(Cliente, cid) is not None
    assert db_session.get(Variante, vid).stock == 10


@pytest.mark.parametrize("role", ["operador", "cliente"])
def test_non_admin_cannot_delete(client, db_session, auth_runtime, deletion_data, role):
    cid, vid, _, other, _ = deletion_data
    user = Usuario(nombre="Sin permiso", email=f"{uuid4()}@example.com", password_hash="ficticio",
                   rol=role, cliente_id=other if role == "cliente" else None)
    db_session.add(user); db_session.commit()
    headers = {"Authorization": "Bearer " + create_access_token(user.id, settings=auth_runtime[0])}
    assert client.delete(f"/clientes/{cid}/definitivo?confirmacion=true", headers=headers).status_code == 403
    db_session.expire_all()
    assert db_session.get(Cliente, cid) is not None
    assert db_session.get(Variante, vid).stock == 10


def test_delete_requires_authentication(client, auth_runtime, deletion_data):
    assert client.delete(f"/clientes/{deletion_data[0]}/definitivo?confirmacion=true").status_code == 401


@pytest.mark.parametrize("blocker", ["sending", "overflow"])
def test_conflicts_rollback_entire_delete(staff_client, db_session, deletion_data, blocker):
    cid, vid, orders, *_ = deletion_data
    if blocker == "sending":
        from datetime import datetime, timezone, timedelta
        db_session.add(Notificacion(id=uuid4().hex, pedido_id=orders[0], tipo="pedido.registrado", payload={},
                                    estado="enviando", reserva_token=uuid4().hex,
                                    reserva_hasta=datetime.now(timezone.utc) + timedelta(minutes=2)))
    else:
        db_session.get(Variante, vid).stock = 2147483647
    db_session.commit()
    assert staff_client.delete(f"/clientes/{cid}/definitivo?confirmacion=true").status_code == 409
    db_session.expire_all()
    assert db_session.get(Cliente, cid) is not None
    assert len(list(db_session.scalars(select(Pedido).where(Pedido.id.in_(orders))))) == 4
    assert db_session.get(Variante, vid).stock == (2147483647 if blocker == "overflow" else 10)


def test_delete_client_without_orders(staff_client, db_session):
    customer = Cliente(nombre="Sin pedidos", email=f"{uuid4()}@example.com", activo=False)
    db_session.add(customer); db_session.commit(); cid = customer.id
    response = staff_client.delete(f"/clientes/{cid}/definitivo?confirmacion=true")
    assert response.status_code == 200
    assert response.json()["pedidos_eliminados"] == 0


@pytest.mark.parametrize("cid,status", [(0,422), (-1,422), (9223372036854775808,422), (9223372036854775807,404)])
def test_delete_invalid_or_missing_id(staff_client, cid, status):
    assert staff_client.delete(f"/clientes/{cid}/definitivo?confirmacion=true").status_code == status


@pytest.mark.parametrize("blocked", [False, True])
def test_linked_account_deleted_atomically_and_tokens_revoked(staff_client, db_session, auth_runtime, deletion_data, blocked):
    from app.modelos import DesafioMFA
    from datetime import datetime, timezone, timedelta
    cid, vid, orders, other, _ = deletion_data
    account = Usuario(nombre="Cuenta para borrar", email=f"{uuid4()}@example.com",
                      password_hash="ficticio", rol="cliente", cliente_id=cid)
    other_account = Usuario(nombre="Cuenta conservada", email=f"{uuid4()}@example.com",
                            password_hash="ficticio", rol="cliente", cliente_id=other)
    staff = list(db_session.scalars(select(Usuario.id).where(Usuario.rol.in_(["admin", "operador"]))))
    db_session.add_all([account, other_account]); db_session.flush()
    challenge = DesafioMFA(id=uuid4().hex, usuario_id=account.id, codigo_hash="a"*64,
                          vence=datetime.now(timezone.utc)+timedelta(minutes=5))
    db_session.add(challenge)
    if blocked: db_session.get(Variante, vid).stock=2147483647
    db_session.commit()
    aid, oid, mid = account.id, other_account.id, challenge.id
    token = create_access_token(aid, settings=auth_runtime[0])
    headers = {"Authorization": "Bearer " + token}
    assert staff_client.get("/auth/me", headers=headers).status_code == 200
    response = staff_client.delete(f"/clientes/{cid}/definitivo?confirmacion=true")
    assert response.status_code == (409 if blocked else 200)
    db_session.expire_all()
    assert (db_session.get(Usuario, aid) is not None) is blocked
    assert (db_session.get(DesafioMFA, mid) is not None) is blocked
    assert (db_session.get(Cliente, cid) is not None) is blocked
    assert staff_client.get("/auth/me", headers=headers).status_code == (200 if blocked else 401)
    assert db_session.get(Usuario, oid) is not None
    assert all(db_session.get(Usuario, uid) is not None for uid in staff)
    assert db_session.get(Variante, vid).stock == (2147483647 if blocked else 14)
