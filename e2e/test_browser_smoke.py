"""Primer recorrido real: login, catálogo responsive, filtros y salida."""
import re
from urllib.parse import urlsplit
import pytest

pytest.importorskip("playwright.sync_api",reason="Instalar e2e/requirements.txt para pruebas de navegador")
from playwright.sync_api import expect


def login(page,account):
    page.get_by_role('textbox',name='Correo electrónico',exact=True).fill(account['email'])
    page.get_by_role('textbox',name='Contraseña',exact=True).fill(account['password'])
    button=page.get_by_role('button',name='Entrar en mi espacio',exact=True)
    for attempt in range(2):
        page.get_by_role('textbox',name='Contraseña',exact=True).fill(account['password'])
        with page.expect_response(lambda r:r.request.method=='POST' and urlsplit(r.url).path=='/auth/token') as result:
            button.click()
        response=result.value
        if response.status!=429:return response
        wait=int(response.headers.get('retry-after','0'))
        assert 1<=wait<=60 and attempt==0
        # Respetar el límite real; no desactivarlo en el servidor de pruebas.
        page.wait_for_timeout(wait*1000)
        expect(button).to_be_enabled()
    raise AssertionError('No se pudo completar el acceso tras respetar Retry-After')


def menu(page):
    button=page.get_by_role('button',name='Abrir menú',exact=True)
    if button.is_visible():button.click()


@pytest.mark.parametrize('width,height',[(1366,900),(768,1024),(375,812)],ids=['escritorio','tablet','movil'])
def test_login_catalog_and_logout(browser_environment,operator,chromium_browser,width,height):
    env=browser_environment
    context=chromium_browser.new_context(viewport={'width':width,'height':height},locale='es-ES')
    # El navegador solo puede solicitar recursos al servidor efímero conocido.
    context.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).netloc==urlsplit(env.url).netloc else route.abort())
    page=context.new_page()
    try:
        page.goto(env.url+'/app/')
        login(page,operator)
        expect(page.get_by_role('heading',name='Hola, Operador.',exact=True)).to_be_visible()
        menu(page)
        page.get_by_role('link',name='Catálogo',exact=True).click()
        expect(page.locator('#catalog-status')).to_have_text('Catálogo actualizado.')
        expect(page.get_by_role('heading',name='CristianVarela',exact=True)).to_be_visible()
        expect(page.get_by_text('VAR-38-VER',exact=True)).to_be_visible()
        expect(page.locator('.catalog-price')).to_have_text(re.compile(r'49,90'))
        expect(page.get_by_role('button',name='Editar modelo',exact=True)).to_be_visible()
        catalog=page.get_by_role('region',name='Catálogo.',exact=True)
        catalog.get_by_label('Modelo',exact=True).fill('CristianVarela')
        catalog.get_by_label('Talla',exact=True).select_option('38')
        catalog.get_by_label('Color',exact=True).select_option('verde')
        catalog.get_by_role('button',name='Aplicar filtros',exact=True).click()
        expect(page.locator('#catalog-status')).to_have_text('Catálogo actualizado.')
        expect(page.get_by_text('VAR-38-VER',exact=True)).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        screenshot=env.output/f'catalogo-{width}.png'
        page.screenshot(path=str(screenshot),full_page=True)
        env.report.setdefault('screenshots',[]).append(screenshot.name)
        menu(page)
        page.get_by_role('button',name='Cerrar sesión',exact=True).click()
        expect(page.get_by_role('button',name='Entrar en mi espacio',exact=True)).to_be_visible()
        expect(page.get_by_text('Has cerrado tu sesión correctamente.',exact=True)).to_be_visible()
        # La aplicación borra las credenciales del formulario al salir.
        expect(page.get_by_role('textbox',name='Contraseña',exact=True)).to_have_value('')
    finally:
        context.close()


def test_wrong_password_keeps_access_closed(browser_environment,operator,chromium_browser):
    context=chromium_browser.new_context(locale='es-ES')
    page=context.new_page()
    try:
        page.goto(browser_environment.url+'/app/')
        response=login(page,{'email':operator['email'],'password':'Incorrecta-solo-pruebas-2026!'})
        assert response.status==401
        expect(page.locator('#login-error')).to_be_visible()
        expect(page.locator('#workspace-view')).to_be_hidden()
        expect(page.get_by_role('button',name='Entrar en mi espacio',exact=True)).to_be_enabled()
    finally:
        context.close()
