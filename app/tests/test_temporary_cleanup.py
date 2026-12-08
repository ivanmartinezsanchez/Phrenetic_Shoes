from datetime import datetime,timedelta,timezone
from uuid import uuid4
import pytest
from sqlalchemy import select
from app.modelos import Usuario,Cliente,Pedido,Variante,Notificacion,DesafioMFA
from app.services.temporary_accounts import purge_account,expired_ids
from app.utils.exceptions import ResourceConflictError
from app.tests.test_client_delete import deletion_data


def account(session,role='operador',*,expiry=None,customer_id=None,name='Temporal'):
    user=Usuario(nombre=name,email=uuid4().hex+'@example.com',password_hash='hash_ficticio',
                 rol=role,fecha_expiracion=expiry,cliente_id=customer_id)
    session.add(user);session.commit();return user


def expired():return datetime.now(timezone.utc)-timedelta(seconds=1)


@pytest.mark.parametrize('role',['admin','operador'])
def test_expired_staff_and_codes_removed_only(db_session,role):
    user=account(db_session,role,expiry=expired());uid=user.id
    permanent=account(db_session,name='IvanMS');pid=permanent.id
    challenge=DesafioMFA(id=uuid4().hex,usuario_id=uid,codigo_hash='x'*64,vence=datetime.now(timezone.utc))
    db_session.add(challenge);db_session.commit();cid=challenge.id
    assert purge_account(db_session,uid)
    db_session.expire_all()
    assert db_session.get(Usuario,uid) is None
    assert db_session.get(DesafioMFA,cid) is None
    assert db_session.get(Usuario,pid) is not None
    assert not purge_account(db_session,uid)


@pytest.mark.parametrize('expiry',[None,'future'])
def test_permanent_and_unexpired_accounts_preserved(db_session,expiry):
    due=datetime.now(timezone.utc)+timedelta(hours=1) if expiry else None
    user=account(db_session,expiry=due);uid=user.id
    assert uid not in expired_ids(db_session,100)
    assert not purge_account(db_session,uid)
    assert db_session.get(Usuario,uid) is not None


def test_expired_client_history_removed_and_stock_returned_once(db_session,deletion_data):
    customer,variant,orders,other,untouched=deletion_data
    user=account(db_session,'cliente',expiry=expired(),customer_id=customer);uid=user.id
    notice=Notificacion(id=uuid4().hex,pedido_id=orders[0],tipo='pedido.registrado',payload={})
    db_session.add(notice);db_session.commit();nid=notice.id
    assert purge_account(db_session,uid)
    db_session.expire_all()
    assert db_session.get(Cliente,customer) is None and db_session.get(Usuario,uid) is None
    assert db_session.get(Notificacion,nid) is None
    assert not list(db_session.scalars(select(Pedido).where(Pedido.id.in_(orders))))
    assert db_session.get(Variante,variant).stock==14
    assert db_session.get(Cliente,other) is not None and db_session.get(Pedido,untouched) is not None
    assert not purge_account(db_session,uid)
    assert db_session.get(Variante,variant).stock==14


def test_expiry_rechecked_after_candidate_was_selected(db_session,deletion_data):
    customer,variant,*_=deletion_data
    user=account(db_session,'cliente',expiry=expired(),customer_id=customer);uid=user.id
    assert uid in expired_ids(db_session,100)
    user.fecha_expiracion=None;db_session.commit()
    with pytest.raises(ResourceConflictError):purge_account(db_session,uid)
    db_session.rollback()
    assert db_session.get(Usuario,uid) is not None and db_session.get(Variante,variant).stock==10


@pytest.mark.parametrize('live',[True,False])
def test_live_notice_defers_and_expired_lease_does_not_block_forever(db_session,deletion_data,live):
    customer,variant,orders,*_=deletion_data
    user=account(db_session,'cliente',expiry=expired(),customer_id=customer);uid=user.id
    now=datetime.now(timezone.utc)
    notice=Notificacion(id=uuid4().hex,pedido_id=orders[0],tipo='pedido.registrado',payload={},
        estado='enviando',reserva_token=uuid4().hex,reserva_hasta=now+timedelta(seconds=60 if live else -1))
    db_session.add(notice);db_session.commit()
    if live:
        with pytest.raises(ResourceConflictError):purge_account(db_session,uid)
        db_session.rollback()
        assert db_session.get(Usuario,uid) is not None and db_session.get(Variante,variant).stock==10
    else:
        assert purge_account(db_session,uid)
        db_session.expire_all();assert db_session.get(Variante,variant).stock==14


def test_stock_overflow_rolls_back_expired_client(db_session,deletion_data):
    customer,variant,*_=deletion_data
    user=account(db_session,'cliente',expiry=expired(),customer_id=customer);uid=user.id
    row=db_session.get(Variante,variant);row.stock=2147483647;db_session.commit()
    with pytest.raises(ResourceConflictError):purge_account(db_session,uid)
    db_session.rollback()
    assert db_session.get(Usuario,uid) is not None and db_session.get(Cliente,customer) is not None


def test_background_loop_runs_and_stops(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from app.services import temporary_accounts
    seen=[]
    async def scenario():
        stop=asyncio.Event()
        def cleaned(factory,limit,*,stop):
            seen.append(limit);stop.set()
            return {'removed':1,'deferred':0,'failed':0}
        monkeypatch.setattr(temporary_accounts,'cleanup_once',cleaned)
        await temporary_accounts.cleanup_loop(stop,SimpleNamespace(CLEANUP_BATCH_SIZE=3,CLEANUP_INTERVAL_SECONDS=10),None)
    asyncio.run(scenario())
    assert seen==[3]


def test_disabled_cleanup_does_not_open_database(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db import session
    monkeypatch.setenv('CLEANUP_ENABLED','false')
    def forbidden():raise AssertionError('No debe abrir una sesión de limpieza')
    monkeypatch.setattr(session,'get_session_factory',forbidden)
    with TestClient(app) as client:assert client.get('/health').json()=={'status':'ok'}


def test_cli_default_only_queries(monkeypatch,capsys):
    from unittest.mock import MagicMock,Mock
    from app import cleanup_temporary as command
    factory=MagicMock();purge=Mock()
    monkeypatch.setattr(command,'get_session_factory',lambda:factory)
    monkeypatch.setattr(command,'expired_ids',lambda session,limit:[1])
    monkeypatch.setattr(command,'cleanup_once',purge)
    assert command.main([])==0
    purge.assert_not_called()
    assert 'Esta orden no ha borrado datos' in capsys.readouterr().out


def test_cli_apply_reports_failure(monkeypatch):
    from app import cleanup_temporary as command
    monkeypatch.setattr(command,'get_session_factory',lambda:None)
    monkeypatch.setattr(command,'cleanup_once',lambda factory,limit:{'removed':0,'deferred':0,'failed':1})
    assert command.main(['--apply'])==1
