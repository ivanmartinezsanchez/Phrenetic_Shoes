"""Fixtures de navegador con infraestructura exclusiva y activación explícita."""
from pathlib import Path
import secrets
import sys

import httpx2 as httpx
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.browser_environment import BrowserEnvironment


def pytest_addoption(parser):
    parser.addoption("--run-e2e",action="store_true",default=False,
                     help="Autoriza levantar el Docker exclusivo para los escenarios e2e")
    parser.addoption("--e2e-output",type=Path,default=None,
                     help="Directorio de informes e2e; CI usa una carpeta temporal del runner")


def pytest_collection_modifyitems(config,items):
    if config.getoption("--run-e2e"):
        return
    for item in items:
        if Path(item.path).resolve().is_relative_to(ROOT/'e2e'):
            item.add_marker(pytest.mark.skip(reason="Usar pytest e2e --run-e2e para activar Docker y navegador"))


def e2e_output(config, *, mail=False):
    destination=config.getoption('--e2e-output')
    if destination is not None:
        return destination.resolve()/('mail' if mail else 'standard')
    return ROOT/('.docker/e2e-mail-results' if mail else '.docker/e2e-results')


@pytest.fixture(scope="session")
def browser_environment(pytestconfig):
    env=BrowserEnvironment(ROOT,e2e_output(pytestconfig))
    try:
        env.start()
        env.report['browser_tests']='running'
        yield env
    except Exception:
        env.report['browser_tests']='failed'
        env.report['status']='failed'
        raise
    finally:
        env.close()
        if env.report.get('cleanup')!='passed':
            pytest.fail('La limpieza del entorno e2e no ha terminado correctamente')


@pytest.fixture(scope="session")
def operator(browser_environment):
    env=browser_environment
    password=secrets.token_urlsafe(32)
    env.private_values.append(password)
    email='e2e-'+secrets.token_hex(6)+'@example.com'
    with httpx.Client(base_url=env.url,timeout=15,trust_env=False) as api:
        response=api.post('/auth/registro',json={'nombre':'Operador E2E','email':email,'password':password,'rol':'operador'})
        if response.status_code!=201:pytest.fail('No se pudo preparar la cuenta ficticia')
        response=api.post('/auth/token',data={'username':email,'password':password})
        if response.status_code!=200:pytest.fail('No se pudo preparar la sesión de datos')
        token=response.json()['access_token'];env.private_values.append(token)
        api.headers['Authorization']='Bearer '+token
        product=api.post('/productos',json={'nombre':'CristianVarela','precio':'49.90','marca':'Datos ficticios E2E'})
        if product.status_code!=201:pytest.fail('No se pudo preparar el catálogo ficticio')
        variant=api.post('/variantes',json={'producto_id':product.json()['id'],'talla':'38','color':'verde','stock':5})
        if variant.status_code!=201:pytest.fail('No se pudo preparar la variante ficticia')
        yield {'email':email,'password':password,'product_id':product.json()['id'],'variant_id':variant.json()['id'],'api':api}


@pytest.fixture(scope="session")
def chromium_browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item,call):
    outcome=yield
    result=outcome.get_result()
    env=item.funcargs.get('browser_environment') or item.funcargs.get('mail_environment')
    if env is None:return
    if result.failed:
        env.report.update(status='failed',browser_tests='failed')
    if result.when=='call':
        env.report.setdefault('scenarios',[]).append({'name':item.name,'outcome':result.outcome})
        if env.report.get('browser_tests')!='failed':env.report['browser_tests']='passed'


@pytest.fixture
def order_data(browser_environment,operator):
    env=browser_environment
    api=operator['api']
    customer=api.post('/clientes',json={'nombre':'Cliente ficticio E2E','email':'pedido-'+secrets.token_hex(6)+'@example.com'})
    if customer.status_code!=201:pytest.fail('No se pudo preparar el cliente ficticio')
    second=api.get('/variantes/sku/VAR-39-ROJ')
    if second.status_code==404:
        second=api.post('/variantes',json={'producto_id':operator['product_id'],'talla':'39','color':'rojo','stock':7})
    if second.status_code not in (200,201):pytest.fail('No se pudo preparar la segunda variante')
    first=api.get('/variantes/'+str(operator['variant_id']))
    if first.status_code!=200:pytest.fail('No se pudo consultar la variante inicial')
    yield {'api':api,'customer_id':customer.json()['id'],'first':first.json(),'second':second.json()}


@pytest.fixture(scope="session")
def role_accounts(browser_environment,operator):
    accounts={'operador':operator}
    for role in ('admin','cliente'):
        password=secrets.token_urlsafe(32)
        browser_environment.private_values.append(password)
        email=role+'-'+secrets.token_hex(6)+'@example.com'
        response=operator['api'].post('/auth/registro',json={'nombre':'Persona E2E','email':email,'password':password,'rol':role})
        if response.status_code!=201:pytest.fail('No se pudo preparar una cuenta ficticia de rol')
        accounts[role]={'email':email,'password':password,'customer_id':response.json()['cliente_id']}
    return accounts


@pytest.fixture(scope="session")
def pagination_data(operator):
    api=operator['api'];pending_id=None
    def checked(method,path,expected=200,**kwargs):
        response=api.request(method,path,**kwargs)
        if response.status_code!=expected:pytest.fail('No se pudieron preparar los datos ficticios de paginación')
        return response.json()
    customer=checked('POST','/clientes',201,json={'nombre':'Cliente CSV, Ficticio','email':'csv-'+secrets.token_hex(6)+'@example.com'})
    other=checked('POST','/clientes',201,json={'nombre':'Otra ficha CSV ficticia','email':'csv-otro-'+secrets.token_hex(6)+'@example.com'})
    def create(cid):return checked('POST','/pedidos',201,json={'cliente_id':cid,'lineas':[{'variante_id':operator['variant_id'],'cantidad':1}]})['id']
    cancelled=[]
    try:
        for _ in range(11):
            oid=create(customer['id']);checked('POST',f'/pedidos/{oid}/cancelar');cancelled.append(oid)
        pending_id=create(customer['id'])
        excluded_id=create(other['id']);checked('POST',f'/pedidos/{excluded_id}/cancelar')
        yield {'customer_id':customer['id'],'cancelled_ids':cancelled,'pending_id':pending_id,'excluded_id':excluded_id}
    finally:
        if pending_id is not None:
            saved=checked('GET',f'/pedidos/{pending_id}')
            if saved['estado']=='pendiente':checked('POST',f'/pedidos/{pending_id}/cancelar')


@pytest.fixture(scope="session")
def observer_account(browser_environment,operator):
    password=secrets.token_urlsafe(32)
    browser_environment.private_values.append(password)
    email='observador-'+secrets.token_hex(6)+'@example.com'
    response=operator['api'].post('/auth/registro',json={'nombre':'Observador E2E','email':email,'password':password,'rol':'operador'})
    if response.status_code!=201:pytest.fail('No se pudo preparar la cuenta observadora ficticia')
    return {'email':email,'password':password}
