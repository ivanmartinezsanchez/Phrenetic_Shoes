"""Pedido multivariante por interfaz y comprobación persistida de importes/stock."""
import re
from urllib.parse import urlsplit
import pytest
pytest.importorskip("playwright.sync_api",reason="Instalar herramientas e2e")
from playwright.sync_api import expect
from e2e.test_browser_smoke import login,menu


@pytest.mark.parametrize('width,height',[(1366,900),(375,812)],ids=['escritorio','movil'])
def test_create_order_totals_cancel_and_stock(browser_environment,operator,order_data,chromium_browser,width,height):
    env=browser_environment;api=order_data['api']
    first,second=order_data['first'],order_data['second']
    context=chromium_browser.new_context(viewport={'width':width,'height':height},locale='es-ES')
    context.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).netloc==urlsplit(env.url).netloc else route.abort())
    page=context.new_page()
    try:
        page.goto(env.url+'/app/')
        login(page,operator)
        expect(page.get_by_role('heading',name='Hola, Operador.',exact=True)).to_be_visible()
        menu(page);page.get_by_role('link',name='Pedidos',exact=True).click()
        page.get_by_role('button',name='Nuevo pedido',exact=False).click()
        editor=page.get_by_role('dialog',name='Nuevo pedido',exact=True)
        expect(editor.get_by_role('button',name='Confirmar pedido',exact=True)).to_be_disabled()
        editor.get_by_label('ID de cliente activo',exact=True).fill(str(order_data['customer_id']))
        editor.get_by_role('button',name='Comprobar cliente',exact=True).click()
        expect(editor.locator('#order-customer-summary')).to_contain_text('Cliente ficticio E2E')
        # Dos adiciones de la misma variante se agrupan en una sola línea.
        for sku,quantity in [(first['sku'],1),(first['sku'],1),(second['sku'],3)]:
            editor.get_by_label('SKU de variante',exact=True).fill(sku)
            editor.get_by_label('Unidades',exact=True).fill(str(quantity))
            editor.get_by_role('button',name='Añadir línea',exact=True).click()
            expect(editor.get_by_label('SKU de variante',exact=True)).to_have_value('')
        expect(editor.locator('#order-draft-body tr')).to_have_count(2)
        expect(editor.locator('#order-draft-body tr').filter(has_text=first['sku'])).to_contain_text('99,80')
        expect(editor.locator('#order-draft-body tr').filter(has_text=second['sku'])).to_contain_text('149,70')
        expect(editor.locator('#order-estimate')).to_have_text(re.compile(r'249,50'))
        with page.expect_response(lambda r:r.request.method=='POST' and urlsplit(r.url).path=='/pedidos') as created:
            editor.get_by_role('button',name='Confirmar pedido',exact=True).click()
        response=created.value
        assert response.status==201
        order=response.json();oid=order['id']
        assert order['total']=='249.50'
        assert sorted(line['subtotal'] for line in order['detalles'])==['149.70','99.80']
        expect(page.locator('#orders-notice')).to_contain_text(f'Pedido #{oid} creado.')
        expect(page.get_by_role('button',name=f'Ver #{oid}',exact=True)).to_be_visible()
        assert api.get(f"/variantes/{first['id']}").json()['stock']==first['stock']-2
        assert api.get(f"/variantes/{second['id']}").json()['stock']==second['stock']-3
        page.get_by_role('button',name=f'Ver #{oid}',exact=True).click()
        detail=page.get_by_role('dialog',name=f'Pedido #{oid}',exact=True)
        expect(detail.locator('#order-detail-total')).to_have_text(re.compile(r'249,50'))
        expect(detail.locator('#order-detail-body tr')).to_have_count(2)
        expect(detail.locator('#order-detail-info')).to_contain_text('Pendiente')
        shot=env.output/f'pedido-detalle-{width}.png'
        detail.screenshot(path=str(shot));env.report.setdefault('screenshots',[]).append(shot.name)
        detail.get_by_role('button',name='Cancelar pedido',exact=True).click()
        confirmation=page.get_by_role('dialog',name='Cancelar pedido',exact=True)
        expect(confirmation.locator('#order-state-summary')).to_contain_text('Se devolverán todas sus unidades al stock.')
        confirmation.get_by_role('button',name='Confirmar',exact=True).click()
        expect(page.locator('#orders-notice')).to_contain_text(f'Pedido #{oid} cancelado; unidades devueltas al stock')
        expect(page.get_by_role('button',name=f'Cancelar #{oid}',exact=True)).to_have_count(0)
        for variant in (first,second):
            assert api.get(f"/variantes/{variant['id']}").json()['stock']==variant['stock']
        saved=api.get(f'/pedidos/{oid}').json()
        assert saved['estado']=='cancelado' and saved['total']=='249.50' and len(saved['detalles'])==2
        # La API también impide una segunda devolución, aunque se salte la interfaz.
        assert api.post(f'/pedidos/{oid}/cancelar').status_code==409
        for variant in (first,second):
            assert api.get(f"/variantes/{variant['id']}").json()['stock']==variant['stock']
        menu(page);page.get_by_role('link',name='Catálogo',exact=True).click()
        expect(page.locator('#catalog-status')).to_have_text('Catálogo actualizado.')
        for variant in (first,second):
            row=page.locator('#catalog-cards tbody tr').filter(has_text=variant['sku'])
            expect(row.locator('td').nth(3)).to_have_text(str(variant['stock']))
        env.report.setdefault('order_checks',[]).append({'viewport':width,'order_id':oid,'total':'249.50','state':'cancelado','stock_restored':True,'double_cancel_rejected':True})
    finally:
        context.close()
