from decimal import Decimal
from uuid import uuid4

import httpx2 as httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select, func

from app.config.settings import NotificationSettings
from app.modelos import Cliente, Producto, Variante, Pedido, DetallePedido
from app.modelos.notificacion import Notificacion
from app.schemas.pedido import PedidoCreate
from app.services import notifications as module
from app.services.pedidos import create_order, cancel_order

FAKE_KEY = 're_' + 'ficticia_solo_para_pruebas_' * 2
PROVIDER_ID = 'c4566540-03f9-4fc3-97f1-27d692a8eca2'


@pytest.fixture
def notify_enabled(monkeypatch):
    monkeypatch.setenv('NOTIFICATIONS_ENABLED', 'true')
    monkeypatch.setenv('NOTIFICATIONS_TEST_TO', 'buzon.pruebas@example.com')
    monkeypatch.setenv('RESEND_API_KEY', FAKE_KEY)
    return NotificationSettings()


@pytest.fixture
def order_inputs(db_session):
    customer = Cliente(nombre='Cliente ficticio', email='cliente.ficticio@example.com')
    product = Producto(nombre='CristianVarela', precio=Decimal('49.90'))
    variant = Variante(producto=product, talla='38', color='verde', stock=8)
    db_session.add_all([customer, variant]); db_session.commit()
    return PedidoCreate(cliente_id=customer.id, lineas=[{'variante_id':variant.id,'cantidad':2}]), variant


def one_notice(session):
    return session.scalar(select(Notificacion))


def test_order_and_cancellation_queue_frozen_test_messages(db_session, order_inputs, notify_enabled):
    data,variant=order_inputs
    order=create_order(db_session,data)
    notice=one_notice(db_session)
    assert notice.tipo=='pedido.registrado' and notice.estado=='pendiente' and notice.intentos==0
    assert notice.payload['to']==['buzon.pruebas@example.com']
    assert '99.80 EUR' in notice.payload['text'] and str(order.id) in notice.payload['subject']
    assert 'cliente.ficticio@example.com' not in str(notice.payload)
    assert variant.stock==6
    original=dict(notice.payload)
    cancel_order(db_session,order.id)
    assert db_session.scalar(select(func.count()).select_from(Notificacion))==2
    assert notice.payload==original
    assert variant.stock==8
    with pytest.raises(Exception):cancel_order(db_session,order.id)
    assert db_session.scalar(select(func.count()).select_from(Notificacion))==2


def test_disabled_notifications_do_not_require_outbox_write(db_session,order_inputs):
    create_order(db_session,order_inputs[0])
    assert one_notice(db_session) is None


def test_queue_failure_rolls_back_order_and_stock(db_session,order_inputs,notify_enabled,monkeypatch):
    from app.services import pedidos
    data,variant=order_inputs
    def fail(session,order,kind):
        module.enqueue_order_notification(session,order,kind)
        session.flush()
        raise RuntimeError('fallo simulado antes del commit')
    monkeypatch.setattr(pedidos,'enqueue_order_notification',fail)
    with pytest.raises(RuntimeError):create_order(db_session,data)
    db_session.rollback()
    assert db_session.get(Variante,variant.id).stock==8
    assert db_session.scalar(select(func.count()).select_from(Pedido))==0
    assert one_notice(db_session) is None


def test_provider_not_called_during_order_transaction(db_session,order_inputs,notify_enabled,monkeypatch):
    monkeypatch.setattr(module,'send_resend',lambda *a,**k:pytest.fail('Se ha llamado a la red'))
    order=create_order(db_session,order_inputs[0])
    assert db_session.get(Pedido,order.id).estado=='pendiente'


def test_delivery_claim_and_provider_contract(db_session,order_inputs,notify_enabled):
    create_order(db_session,order_inputs[0]);notice=one_notice(db_session);calls=[]
    def handle(request):
        calls.append(request)
        assert request.url==httpx.URL('https://api.resend.com/emails')
        assert request.headers['Idempotency-Key']=='phrenetic/'+notice.id
        assert request.headers['Authorization']=='Bearer '+FAKE_KEY
        assert notice.estado=='enviando' and notice.intentos==1
        return httpx.Response(200,json={'id':PROVIDER_ID})
    transport=httpx.MockTransport(handle)
    assert module.deliver_one(db_session,notify_enabled,transport=transport)
    assert notice.estado=='aceptada' and notice.proveedor_id==PROVIDER_ID
    assert not module.deliver_one(db_session,notify_enabled,transport=transport)
    assert len(calls)==1


@pytest.mark.parametrize('status,state,code',[(400,'fallida','rechazo_proveedor'),(401,'fallida','rechazo_proveedor'),(403,'fallida','rechazo_proveedor'),(429,'reintento','limite_proveedor'),(500,'reintento','proveedor_resultado_incierto'),(503,'reintento','proveedor_resultado_incierto'),(302,'fallida','rechazo_proveedor')])
def test_external_failure_preserves_order_and_does_not_retry_before_due(db_session,order_inputs,notify_enabled,status,state,code,caplog):
    order=create_order(db_session,order_inputs[0]);notice=one_notice(db_session)
    transport=httpx.MockTransport(lambda r:httpx.Response(status,json={'error':FAKE_KEY}))
    assert module.deliver_one(db_session,notify_enabled,transport=transport)
    assert notice.estado==state and notice.error_codigo==code and notice.intentos==1
    assert db_session.get(Pedido,order.id).estado=='pendiente' and order_inputs[1].stock==6
    assert not module.deliver_one(db_session,notify_enabled,transport=transport)
    assert FAKE_KEY not in caplog.text and 'buzon.pruebas@example.com' not in caplog.text


def test_timeout_schedules_retry_without_immediate_resend(db_session,order_inputs,notify_enabled):
    create_order(db_session,order_inputs[0]);notice=one_notice(db_session)
    def timeout(request):raise httpx.ReadTimeout('contenido privado',request=request)
    assert module.deliver_one(db_session,notify_enabled,transport=httpx.MockTransport(timeout))
    assert notice.estado=='reintento' and notice.resultado_incierto and notice.error_codigo=='red_resultado_incierto'
    assert not module.deliver_one(db_session,notify_enabled,transport=httpx.MockTransport(timeout))


@pytest.mark.parametrize('response',[{}, {'id':None}, {'id':'incorrecto'}, {'id':42}])
def test_invalid_success_is_uncertain(db_session,order_inputs,notify_enabled,response):
    create_order(db_session,order_inputs[0]);notice=one_notice(db_session)
    module.deliver_one(db_session,notify_enabled,transport=httpx.MockTransport(lambda r:httpx.Response(200,json=response)))
    assert notice.estado=='reintento' and notice.resultado_incierto and notice.proveedor_id is None


def test_changed_recipient_blocks_old_notice(db_session,order_inputs,notify_enabled,monkeypatch):
    create_order(db_session,order_inputs[0]);notice=one_notice(db_session)
    monkeypatch.setenv('NOTIFICATIONS_TEST_TO','otro@example.com')
    module.deliver_one(db_session,NotificationSettings(),transport=httpx.MockTransport(lambda r:pytest.fail('Destino incorrecto')))
    assert notice.estado=='fallida' and notice.error_codigo=='destino_no_autorizado'


def test_no_key_does_not_claim_notice(db_session,order_inputs,notify_enabled):
    create_order(db_session,order_inputs[0]);notice=one_notice(db_session)
    with pytest.raises(module.DeliveryError):module.deliver_one(db_session,NotificationSettings(RESEND_API_KEY=''))
    assert notice.estado=='pendiente' and notice.intentos==0


@pytest.mark.parametrize('values',[{'NOTIFICATIONS_ENABLED':True},{'NOTIFICATIONS_TEST_TO':'invalido'},{'RESEND_API_KEY':'secret-mal-formado'},{'NOTIFICATIONS_TIMEOUT_SECONDS':0},{'NOTIFICATIONS_TIMEOUT_SECONDS':float('inf')}])
def test_invalid_configuration(values):
    with pytest.raises(ValidationError):NotificationSettings(_env_file=None,**values)


def test_secret_is_redacted(notify_enabled):
    assert FAKE_KEY not in repr(notify_enabled)


def test_process_crash_does_not_automatically_resend(db_session,order_inputs,notify_enabled,monkeypatch):
    create_order(db_session,order_inputs[0]);notice=one_notice(db_session)
    def crash(*args,**kwargs):raise RuntimeError('proceso interrumpido')
    monkeypatch.setattr(module,'send_resend',crash)
    with pytest.raises(RuntimeError):module.deliver_one(db_session,notify_enabled)
    db_session.expire_all()
    assert notice.estado=='enviando' and notice.intentos==1
    assert not module.deliver_one(db_session,notify_enabled)


# Fixture existente: base UUID independiente, eliminada al terminar.
from app.tests.test_usuarios_schema import temporary_users_database


def test_two_workers_do_not_send_same_notice(temporary_users_database,test_engine,notify_enabled):
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db.prepare_tests import _prepare_schema
    _prepare_schema(temporary_users_database)
    url=test_engine.url.set(database=temporary_users_database.info.dbname)
    engine=create_engine(url,hide_parameters=True)
    entered,release=Event(),Event()
    calls=[]
    try:
        with Session(engine,expire_on_commit=False) as session:
            customer=Cliente(nombre='Prueba paralela',email='paralela@example.com')
            product=Producto(nombre='CristianVarela',precio=Decimal('49.90'))
            variant=Variante(producto=product,talla='38',color='verde',stock=3)
            session.add_all([customer,variant]);session.commit()
            create_order(session,PedidoCreate(cliente_id=customer.id,lineas=[{'variante_id':variant.id,'cantidad':1}]))
        def handle(request):
            calls.append(request);entered.set()
            assert release.wait(5)
            return httpx.Response(200,json={'id':PROVIDER_ID})
        def worker():
            with Session(engine,expire_on_commit=False) as session:
                return module.deliver_one(session,notify_enabled,transport=httpx.MockTransport(handle))
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(worker)
            try:
                assert entered.wait(5)
                with Session(engine,expire_on_commit=False) as session:
                    assert not module.deliver_one(session,notify_enabled,transport=httpx.MockTransport(lambda r:pytest.fail('Envío duplicado')))
            finally:release.set()
            assert future.result(timeout=5)
        with Session(engine) as session:
            notice=one_notice(session)
            assert notice.estado=='aceptada' and notice.intentos==1
        assert len(calls)==1
    finally:engine.dispose()
