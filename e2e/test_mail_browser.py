"""Correo y MFA reales hasta el límite del transporte, sustituido por un buzón aislado."""
import secrets
from urllib.parse import urlsplit
import httpx2 as httpx
import pytest
pytest.importorskip('playwright.sync_api')
from playwright.sync_api import expect
from scripts.browser_environment import BrowserEnvironment
from e2e.conftest import ROOT,e2e_output
from e2e.test_browser_smoke import login


@pytest.fixture(scope='module')
def mail_environment(pytestconfig):
    env=BrowserEnvironment(ROOT,e2e_output(pytestconfig,mail=True),mail=True)
    try:
        env.start()
        yield env
    except Exception:
        env.report['status']='failed'
        raise
    finally:
        env.close()
        if env.report.get('cleanup')!='passed':pytest.fail('Limpieza del buzón no completada')


def register(api,env,role):
    password=secrets.token_urlsafe(32);env.private_values.append(password)
    email=role+'-'+secrets.token_hex(6)+'@example.com'
    response=api.post('/auth/registro',json={'nombre':'Persona E2E','email':email,'password':password,'rol':role})
    if response.status_code!=201:pytest.fail('No se pudo preparar la cuenta ficticia de correo')
    return {'email':email,'password':password}


def messages(env):
    with httpx.Client(trust_env=False) as client:
        response=client.get(env.mailbox_url+'/messages',headers={'Authorization':'Bearer '+env.mailbox_token})
        if response.status_code!=200:pytest.fail('No se pudo consultar el buzón temporal')
        return response.json()


def test_admin_mfa_wrong_correct_and_replay(mail_environment,chromium_browser):
    env=mail_environment
    with httpx.Client(base_url=env.url,trust_env=False) as api:
        account=register(api,env,'admin')
        context=chromium_browser.new_context(locale='es-ES')
        context.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).netloc==urlsplit(env.url).netloc else route.abort())
        page=context.new_page()
        try:
            page.goto(env.url+'/app/')
            response=login(page,account)
            challenge=response.json()
            assert challenge.get('mfa_required') is True and 'access_token' not in challenge
            expect(page.locator('#mfa-form')).to_be_visible()
            expect(page.locator('#workspace-view')).to_be_hidden()
            assert api.get(env.mailbox_url+'/messages').status_code==401
            captured=[m for m in messages(env) if m['kind']=='mfa' and m['to']==account['email']]
            assert len(captured)==1
            code=captured[0]['code'];env.private_values.append(code)
            if not (len(code)==6 and code.isdigit()):pytest.fail('Formato de código incorrecto')
            wrong='000000' if code!='000000' else '111111'
            page.get_by_label('Código de seis dígitos',exact=True).fill(wrong)
            with page.expect_response(lambda r:'/auth/mfa/verificar' in r.url) as denied:
                page.get_by_role('button',name='Verificar y entrar',exact=True).click()
            assert denied.value.status==401
            expect(page.locator('#mfa-form')).to_be_visible()
            expect(page.locator('#workspace-view')).to_be_hidden()
            page.get_by_label('Código de seis dígitos',exact=True).fill(code)
            with page.expect_response(lambda r:'/auth/mfa/verificar' in r.url) as accepted:
                page.get_by_role('button',name='Verificar y entrar',exact=True).click()
            assert accepted.value.status==200
            env.private_values.append(accepted.value.json()['access_token'])
            expect(page.get_by_role('heading',name='Hola, Persona.',exact=True)).to_be_visible()
            replay=api.post('/auth/mfa/verificar',json={'challenge_id':challenge['challenge_id'],'codigo':code})
            assert replay.status_code==401
            expect(page.locator('#dashboard-status')).to_have_text('Resumen actualizado.')
            page.screenshot(path=str(env.output/'administrador-mfa-verificado.png'))
            env.report['mfa_browser_checks']={'challenge_required':True,'wrong_code_rejected':True,
                'correct_code_accepted':True,'reused_code_rejected':True,'codes_saved':False}
        finally:context.close()


def test_order_notifications_are_delivered_once(mail_environment):
    env=mail_environment
    with httpx.Client(base_url=env.url,trust_env=False,timeout=15) as api:
        account=register(api,env,'operador')
        response=api.post('/auth/token',data={'username':account['email'],'password':account['password']})
        assert response.status_code==200
        token=response.json()['access_token'];env.private_values.append(token)
        api.headers['Authorization']='Bearer '+token
        def checked(method,path,expected=200,**kwargs):
            result=api.request(method,path,**kwargs)
            if result.status_code!=expected:pytest.fail('Preparación o operación de pedido de correo incorrecta')
            return result.json()
        product=checked('POST','/productos',201,json={'nombre':'CristianVarela','precio':'49.90'})
        variant=checked('POST','/variantes',201,json={'producto_id':product['id'],'talla':'38','color':'verde','stock':3})
        customer=checked('POST','/clientes',201,json={'nombre':'Cliente ficticio E2E','email':'pedido@example.com'})
        order=checked('POST','/pedidos',201,json={'cliente_id':customer['id'],'lineas':[{'variante_id':variant['id'],'cantidad':1}]})
        checked('POST',f"/pedidos/{order['id']}/cancelar")
        assert checked('GET',f"/variantes/{variant['id']}")['stock']==3
        env.compose('--profile','mail','run','--rm','worker')
        delivered=[m for m in messages(env) if m['kind']=='order']
        assert len(delivered)==2 and len({m['id'] for m in delivered})==2
        for message in delivered:
            assert message['payload']['to']==['orders@example.com']
            assert '49.90' in message['payload']['text']
        subjects=[m['payload']['subject'] for m in delivered]
        assert any('registrado' in s for s in subjects) and any('cancelado' in s for s in subjects)
        env.compose('--profile','mail','run','--rm','worker')
        assert len([m for m in messages(env) if m['kind']=='order'])==2
        probe = """from app.container_entrypoint import load_secrets
load_secrets()
from app.db.session import get_engine
from sqlalchemy import text
with get_engine().connect() as connection:
    rows=connection.execute(text('select estado, intentos, proveedor_id is not null from notificaciones')).all()
    assert len(rows)==2
    assert all(state=='aceptada' and attempts==1 and provider for state,attempts,provider in rows)
print('Dos avisos aceptados, un intento cada uno, confirmados en PostgreSQL.')
"""
        env.compose('exec','-T','api','python','-',input=probe)
        env.report['mail_checks']={'registered_and_cancelled':True,'two_messages':True,
            'amount_verified':True,'database_accepted_once':True,'second_pass_no_duplicates':True,'stock_restored':True,
            'external_provider_contacted':False,'order_actions':'HTTP API; browser order journey tested separately'}
