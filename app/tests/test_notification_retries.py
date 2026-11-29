from datetime import timedelta
from threading import Event
from concurrent.futures import ThreadPoolExecutor

import httpx2 as httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.config.settings import NotificationSettings
from app.modelos import Cliente, Producto, Variante
from app.modelos.notificacion import Notificacion
from app.schemas.pedido import PedidoCreate
from app.services.pedidos import create_order
from app.services import notifications as module
from app.tests.test_notifications import notify_enabled, order_inputs, one_notice, PROVIDER_ID, temporary_users_database


def start(session, inputs):
    create_order(session, inputs[0])
    return one_notice(session), session.scalar(select(func.clock_timestamp()))


@pytest.mark.parametrize('status',[429,500,503])
def test_retry_at_due_keeps_key_body_and_historical_data(db_session,order_inputs,notify_enabled,status):
    notice,now=start(db_session,order_inputs);requests=[]
    def send(request):
        requests.append(request)
        return httpx.Response(status) if len(requests)==1 else httpx.Response(200,json={'id':PROVIDER_ID})
    transport=httpx.MockTransport(send)
    assert module.deliver_one(db_session,notify_enabled,transport=transport,now=now)
    due=notice.proximo_intento
    assert due>=now+timedelta(seconds=60) and notice.estado=='reintento'
    assert not module.deliver_one(db_session,notify_enabled,transport=transport,now=due-timedelta(microseconds=1))
    assert module.deliver_one(db_session,notify_enabled,transport=transport,now=due)
    assert notice.estado=='aceptada' and notice.intentos==2 and not notice.resultado_incierto
    assert requests[0].headers['Idempotency-Key']==requests[1].headers['Idempotency-Key']
    assert requests[0].content==requests[1].content
    assert order_inputs[1].stock==6


def test_attempt_budget_stops_without_restarting_window(db_session,order_inputs,notify_enabled):
    notice,now=start(db_session,order_inputs);first=now
    transport=httpx.MockTransport(lambda r:httpx.Response(503))
    for attempt in range(1,5):
        assert module.deliver_one(db_session,notify_enabled,transport=transport,now=now)
        assert notice.intentos==attempt
        assert notice.fecha_primer_intento==first
        assert notice.fecha_limite==first+timedelta(hours=23)
        now=notice.proximo_intento
    assert notice.estado=='agotada' and notice.resultado_incierto
    assert not module.deliver_one(db_session,notify_enabled,transport=transport,now=first+timedelta(hours=1))


def test_expired_window_never_contacts_provider(db_session,order_inputs,notify_enabled):
    notice,now=start(db_session,order_inputs)
    module.deliver_one(db_session,notify_enabled,transport=httpx.MockTransport(lambda r:httpx.Response(503)),now=now)
    assert not module.deliver_one(db_session,notify_enabled,now=now+timedelta(hours=23),transport=httpx.MockTransport(lambda r:pytest.fail('Ventana vencida')))
    assert notice.estado=='revision' and notice.intentos==1


@pytest.mark.parametrize('retry_after',['600','82800'])
def test_retry_after_respected_or_reviewed(db_session,order_inputs,notify_enabled,retry_after):
    notice,now=start(db_session,order_inputs)
    module.deliver_one(db_session,notify_enabled,now=now,transport=httpx.MockTransport(lambda r:httpx.Response(429,headers={'Retry-After':retry_after})))
    if retry_after=='600':
        assert notice.proximo_intento>=now+timedelta(seconds=600) and notice.estado=='reintento'
    else:assert notice.estado=='revision'


@pytest.mark.parametrize('name',['daily_quota_exceeded','monthly_quota_exceeded'])
def test_quota_requires_manual_review_not_automatic_paid_upgrade(db_session,order_inputs,notify_enabled,name):
    notice,now=start(db_session,order_inputs)
    module.deliver_one(db_session,notify_enabled,now=now,transport=httpx.MockTransport(lambda r:httpx.Response(429,json={'name':name})))
    assert notice.estado=='fallida' and notice.error_codigo=='cuota_proveedor'
    assert not module.deliver_one(db_session,notify_enabled,now=now+timedelta(hours=1))


@pytest.mark.parametrize('name,state',[('concurrent_idempotent_requests','reintento'),('invalid_idempotent_request','fallida')])
def test_idempotency_conflict_classification(db_session,order_inputs,notify_enabled,name,state):
    notice,now=start(db_session,order_inputs)
    module.deliver_one(db_session,notify_enabled,now=now,transport=httpx.MockTransport(lambda r:httpx.Response(409,json={'name':name})))
    assert notice.estado==state


def test_expired_reservation_recovers_same_message(db_session,order_inputs,notify_enabled,monkeypatch):
    notice,now=start(db_session,order_inputs)
    original=module.send_resend
    def crash(*a,**kw):raise RuntimeError('proceso detenido')
    monkeypatch.setattr(module,'send_resend',crash)
    with pytest.raises(RuntimeError):module.deliver_one(db_session,notify_enabled,now=now)
    token=notice.reserva_token
    assert token and notice.estado=='enviando'
    assert not module.deliver_one(db_session,notify_enabled,now=now+timedelta(seconds=119))
    monkeypatch.setattr(module,'send_resend',original)
    assert module.deliver_one(db_session,notify_enabled,now=now+timedelta(seconds=121),transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'id':PROVIDER_ID})))
    assert notice.estado=='aceptada' and notice.intentos==2 and notice.reserva_token is None


def test_crash_recovered_after_window_stops_without_sending(db_session,order_inputs,notify_enabled,monkeypatch):
    notice,now=start(db_session,order_inputs)
    monkeypatch.setattr(module,'send_resend',lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('caída')))
    with pytest.raises(RuntimeError):module.deliver_one(db_session,notify_enabled,now=now)
    assert not module.deliver_one(db_session,notify_enabled,now=now+timedelta(days=2))
    assert notice.estado=='revision' and notice.intentos==1 and notice.resultado_incierto


def test_body_is_immutable_in_postgresql(db_session,order_inputs,notify_enabled):
    notice,_=start(db_session,order_inputs)
    notice.payload={**notice.payload,'subject':'modificado'}
    with pytest.raises(IntegrityError):db_session.commit()
    db_session.rollback()


def test_retry_window_cannot_be_extended_in_postgresql(db_session,order_inputs,notify_enabled):
    notice,now=start(db_session,order_inputs)
    module.deliver_one(db_session,notify_enabled,now=now,transport=httpx.MockTransport(lambda r:httpx.Response(503)))
    notice.fecha_primer_intento+=timedelta(hours=1);notice.fecha_limite+=timedelta(hours=1)
    with pytest.raises(IntegrityError):db_session.commit()
    db_session.rollback()


@pytest.fixture
def persistent_notice(temporary_users_database,test_engine,notify_enabled):
    from app.db.prepare_tests import _prepare_schema
    _prepare_schema(temporary_users_database)
    engine=create_engine(test_engine.url.set(database=temporary_users_database.info.dbname),hide_parameters=True)
    try:
        with Session(engine,expire_on_commit=False) as s:
            customer=Cliente(nombre='Persistencia ficticia',email='persistencia@example.com')
            product=Producto(nombre='CristianVarela',precio='49.90')
            variant=Variante(producto=product,talla='38',color='verde',stock=3)
            s.add_all([customer,variant]);s.commit()
            create_order(s,PedidoCreate(cliente_id=customer.id,lineas=[{'variante_id':variant.id,'cantidad':1}]))
            key=one_notice(s).id;now=s.scalar(select(func.clock_timestamp()))
        yield engine,key,now
    finally:engine.dispose()


def test_new_process_resumes_persisted_retry(persistent_notice,notify_enabled):
    engine,key,now=persistent_notice
    with Session(engine,expire_on_commit=False) as s:
        module.deliver_one(s,notify_enabled,now=now,transport=httpx.MockTransport(lambda r:httpx.Response(503)))
        due=s.get(Notificacion,key).proximo_intento
    with Session(engine,expire_on_commit=False) as s:
        assert module.deliver_one(s,notify_enabled,now=due,transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'id':PROVIDER_ID})))
    with Session(engine) as s:
        notice=s.get(Notificacion,key)
        assert notice.estado=='aceptada' and notice.intentos==2


def test_old_worker_result_cannot_overwrite_new_owner(persistent_notice,notify_enabled):
    engine,key,now=persistent_notice;entered,release=Event(),Event();requests=[]
    def first_handler(request):
        requests.append(request);entered.set();assert release.wait(5)
        return httpx.Response(503)
    def old_worker():
        with Session(engine,expire_on_commit=False) as s:
            return module.deliver_one(s,notify_enabled,now=now,transport=httpx.MockTransport(first_handler))
    def recovered_handler(request):
        requests.append(request)
        return httpx.Response(200,json={'id':PROVIDER_ID})
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(old_worker)
        try:
            assert entered.wait(5)
            with Session(engine,expire_on_commit=False) as s:
                assert module.deliver_one(s,notify_enabled,now=now+timedelta(seconds=121),transport=httpx.MockTransport(recovered_handler))
        finally:release.set()
        assert future.result(timeout=5)
    with Session(engine) as s:
        notice=s.get(Notificacion,key)
        assert notice.estado=='aceptada' and notice.proveedor_id==PROVIDER_ID and notice.intentos==2
    assert requests[0].content==requests[1].content
    assert requests[0].headers['Idempotency-Key']==requests[1].headers['Idempotency-Key']


@pytest.mark.parametrize('config',[{'NOTIFICATIONS_MAX_ATTEMPTS':0},{'NOTIFICATIONS_MAX_ATTEMPTS':9},{'NOTIFICATIONS_RETRY_BASE_SECONDS':0},{'NOTIFICATIONS_POLL_SECONDS':0},{'NOTIFICATIONS_LEASE_SECONDS':10}])
def test_retry_configuration_has_bounds(config):
    with pytest.raises(ValidationError):NotificationSettings(_env_file=None,**config)


def test_watch_requires_explicit_send():
    from app.deliver_notifications import main
    with pytest.raises(SystemExit) as result:main(['--watch'])
    assert result.value.code==2


def test_continuous_worker_stops_cleanly(monkeypatch,capsys):
    from contextlib import nullcontext
    from app import deliver_notifications as cli
    calls=[];ticks=[]
    monkeypatch.setattr(cli,'get_session_factory',lambda:lambda:nullcontext(object()))
    monkeypatch.setattr(cli,'deliver_one',lambda *a,**kw:calls.append(1) and False)
    def stop_after_two(seconds):
        ticks.append(seconds)
        if len(ticks)==2:raise KeyboardInterrupt
    monkeypatch.setattr(cli.time,'sleep',stop_after_two)
    assert cli.main(['--send','--watch'])==0
    assert len(calls)==2
    assert 'detenido' in capsys.readouterr().out


def test_legacy_uncertain_notices_require_review_on_migration(temporary_users_database):
    import json
    from pathlib import Path
    from uuid import uuid4
    c=temporary_users_database
    folder=Path(__file__).resolve().parents[2]/'database'
    for script in ('001_esquema.sql','004_usuarios.sql','006_notificaciones.sql'):
        c.execute((folder/script).read_text(encoding='utf-8'),prepare=False)
    customer=c.execute("INSERT INTO clientes(nombre,email) VALUES ('Legado ficticio','legado@example.com') RETURNING id").fetchone()[0]
    payload={'subject':'Legado','to':['ficticio@example.com']}
    keys={}
    for state in ('pendiente','enviando','incierta','aceptada','fallida'):
        order=c.execute('INSERT INTO pedidos(cliente_id) VALUES (%s) RETURNING id',(customer,)).fetchone()[0]
        key=uuid4().hex;keys[state]=key
        c.execute("INSERT INTO notificaciones(id,pedido_id,tipo,payload,estado,intentos,fecha_intento) VALUES (%s,%s,'pedido.registrado',%s,%s,%s,CASE WHEN %s THEN CURRENT_TIMESTAMP ELSE NULL END)",(key,order,json.dumps(payload),state,0 if state=='pendiente' else 1,state!='pendiente'))
    before=c.execute('SELECT id,cliente_id,estado FROM pedidos ORDER BY id').fetchall()
    c.execute((folder/'007_reintentos_notificaciones.sql').read_text(encoding='utf-8'),prepare=False)
    assert c.execute('SELECT id,cliente_id,estado FROM pedidos ORDER BY id').fetchall()==before
    for original,key in keys.items():
        state,body,uncertain=c.execute('SELECT estado,payload,resultado_incierto FROM notificaciones WHERE id=%s',(key,)).fetchone()
        assert state==('revision' if original in {'enviando','incierta'} else original)
        assert body==payload and uncertain==(original in {'enviando','incierta'})


def test_lost_claim_is_checked_before_contacting_provider(db_session,order_inputs,notify_enabled,monkeypatch):
    notice,now=start(db_session,order_inputs)
    real_clock=module._clock
    ticks=iter([now,now,now+timedelta(days=2),now+timedelta(days=2)])
    monkeypatch.setattr(module,'_clock',lambda session,ignored:next(ticks))
    assert module.deliver_one(db_session,notify_enabled,transport=httpx.MockTransport(lambda r:pytest.fail('Reserva vencida')))
    assert notice.estado=='revision' and notice.intentos==1
