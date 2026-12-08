"""Rechazo por stock cambiante y permisos de admin/operador/cliente."""
from urllib.parse import urlsplit
import pytest
import httpx2 as httpx
pytest.importorskip("playwright.sync_api",reason="Instalar herramientas e2e")
from playwright.sync_api import expect
from e2e.test_browser_smoke import login,menu


@pytest.mark.parametrize('width,height',[(1366,900),(375,812)],ids=['escritorio','movil'])
def test_insufficient_stock_is_atomic(browser_environment,operator,order_data,chromium_browser,width,height):
    env=browser_environment;api=order_data['api']
    first,second=order_data['first'],order_data['second']
    context=chromium_browser.new_context(viewport={'width':width,'height':height},locale='es-ES')
    page=context.new_page();adjusted=False
    try:
        page.goto(env.url+'/app/');login(page,operator)
        expect(page.get_by_role('heading',name='Hola, Operador.',exact=True)).to_be_visible()
        menu(page);page.get_by_role('link',name='Pedidos',exact=True).click()
        page.get_by_role('button',name='Nuevo pedido',exact=False).click()
        editor=page.get_by_role('dialog',name='Nuevo pedido',exact=True)
        editor.get_by_label('ID de cliente activo',exact=True).fill(str(order_data['customer_id']))
        editor.get_by_role('button',name='Comprobar cliente',exact=True).click()
        expect(editor.locator('#order-customer-summary')).to_contain_text('Cliente ficticio E2E')
        # La interfaz bloquea cantidades que ya sabe que exceden el stock.
        editor.get_by_label('SKU de variante',exact=True).fill(first['sku'])
        editor.get_by_label('Unidades',exact=True).fill(str(first['stock']+1))
        editor.get_by_role('button',name='Añadir línea',exact=True).click()
        expect(editor.locator('#order-create-error')).to_contain_text('stock consultado insuficiente')
        expect(editor.locator('#order-draft-body tr')).to_have_count(0)
        for variant,quantity in [(first,1),(second,2)]:
            editor.get_by_label('SKU de variante',exact=True).fill(variant['sku'])
            editor.get_by_label('Unidades',exact=True).fill(str(quantity))
            editor.get_by_role('button',name='Añadir línea',exact=True).click()
            expect(editor.get_by_label('SKU de variante',exact=True)).to_have_value('')
        expect(editor.locator('#order-draft-body tr')).to_have_count(2)
        # Otro movimiento deja menos stock después de preparar el borrador.
        assert second['stock']>=2
        response=api.post(f"/variantes/{second['id']}/ajustes",json={'cantidad':1-second['stock']})
        assert response.status_code==200
        adjusted=True
        before=api.get('/pedidos',params={'cliente_id':order_data['customer_id']}).json()['total']
        with page.expect_response(lambda r:r.request.method=='POST' and urlsplit(r.url).path=='/pedidos') as result:
            editor.get_by_role('button',name='Confirmar pedido',exact=True).click()
        assert result.value.status==409
        expect(editor.locator('#order-create-error')).to_contain_text('Stock insuficiente')
        expect(editor).to_be_visible()
        assert api.get('/pedidos',params={'cliente_id':order_data['customer_id']}).json()['total']==before
        assert api.get(f"/variantes/{first['id']}").json()['stock']==first['stock']
        assert api.get(f"/variantes/{second['id']}").json()['stock']==1
        shot=env.output/f'stock-rechazado-{width}.png'
        editor.screenshot(path=str(shot));env.report.setdefault('screenshots',[]).append(shot.name)
        env.report.setdefault('stock_rejections',[]).append({'viewport':width,'http_status':409,'orders_unchanged':True,'no_partial_discount':True})
    finally:
        context.close()
        if adjusted:
            restored=api.post(f"/variantes/{second['id']}/reposiciones",json={'cantidad':second['stock']-1})
            assert restored.status_code==200 and restored.json()['stock']==second['stock']


@pytest.mark.parametrize('role',['admin','operador','cliente'])
def test_role_controls_and_server_permissions(browser_environment,operator,role_accounts,order_data,chromium_browser,role):
    env=browser_environment
    context=chromium_browser.new_context(viewport={'width':1366,'height':900},locale='es-ES')
    page=context.new_page()
    try:
        page.goto(env.url+'/app/')
        response=login(page,role_accounts[role]);assert response.status==200
        token=response.json()['access_token'];env.private_values.append(token)
        expect(page.get_by_role('heading',name=('Hola, Operador.' if role=='operador' else 'Hola, Persona.'),exact=True)).to_be_visible()
        if role=='cliente':
            expect(page.get_by_role('link',name='Clientes',exact=True)).to_have_count(0)
            expect(page.get_by_role('link',name='Existencias',exact=True)).to_have_count(0)
        else:
            page.get_by_role('link',name='Clientes',exact=True).click()
            expect(page.locator('#clients-status')).to_have_text('Listado actualizado.')
            delete_buttons=page.get_by_role('button',name='Borrar definitivamente a Cliente ficticio E2E',exact=False)
            if role=='admin':assert delete_buttons.count()>0
            else:expect(delete_buttons).to_have_count(0)
        page.get_by_role('link',name='Catálogo',exact=True).click()
        expect(page.locator('#catalog-status')).to_have_text('Catálogo actualizado.')
        if role=='cliente':
            expect(page.get_by_role('button',name='Nuevo modelo',exact=False)).to_have_count(0)
            expect(page.get_by_role('button',name='Editar modelo',exact=True)).to_have_count(0)
        else:
            expect(page.get_by_role('button',name='Nuevo modelo',exact=False)).to_be_visible()
            expect(page.get_by_role('button',name='Editar modelo',exact=True)).to_be_visible()
        with httpx.Client(base_url=env.url,headers={'Authorization':'Bearer '+token},timeout=15,trust_env=False) as api:
            target=order_data['customer_id'];variant=order_data['first']
            before=operator['api'].get(f"/variantes/{variant['id']}").json()['stock']
            assert api.get('/clientes').status_code==(403 if role=='cliente' else 200)
            # Sin confirmación no se borra nada; 422 demuestra acceso de administrador.
            assert api.delete(f'/clientes/{target}/definitivo?confirmacion=false').status_code==(422 if role=='admin' else 403)
            if role=='cliente':
                assert api.post('/productos',json={'nombre':'Producto ficticio no autorizado','precio':'1.00'}).status_code==403
                assert api.post(f"/variantes/{variant['id']}/reposiciones",json={'cantidad':1}).status_code==403
                assert api.post('/pedidos',json={'cliente_id':target,'lineas':[{'variante_id':variant['id'],'cantidad':1}]}).status_code==403
                assert api.get('/pedidos',params={'cliente_id':target}).status_code==403
                assert api.get('/pedidos').status_code==200
                menu(page);page.get_by_role('link',name='Pedidos',exact=True).click()
                page.get_by_role('button',name='Nuevo pedido',exact=False).click()
                editor=page.get_by_role('dialog',name='Nuevo pedido',exact=True)
                expect(editor.get_by_label('ID de cliente activo',exact=True)).to_be_hidden()
                expect(editor.locator('#order-customer-summary')).to_contain_text('Pedido para tu ficha de cliente')
                editor.get_by_role('button',name='Descartar borrador',exact=True).click()
            assert operator['api'].get(f"/variantes/{variant['id']}").json()['stock']==before
        env.report.setdefault('role_checks',[]).append({'role':role,'ui_controls_checked':True,'server_permissions_checked':True,'no_unauthorized_stock_change':True,'mfa_tested':False})
    finally:
        context.close()
