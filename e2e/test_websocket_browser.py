"""Dos cuentas y contextos reales: aviso WebSocket, refresco y borrador protegido."""
import json
from urllib.parse import urlsplit
import pytest
pytest.importorskip("playwright.sync_api",reason="Instalar herramientas e2e")
from playwright.sync_api import expect
from e2e.test_browser_smoke import login,menu


def observe(page):
    sockets=[];events=[]
    def received(payload):
        if not isinstance(payload,str):return
        try:event=json.loads(payload)
        except ValueError:return
        if event.get('tipo') in {'conexion.lista','stock.actualizado','catalogo.actualizado'}:
            # Nunca registrar frames enviados: contienen la autenticación.
            events.append({key:event.get(key) for key in ('id','tipo','variante_id','stock')})
    def opened(socket):
        assert urlsplit(socket.url).path=='/ws/eventos'
        assert not urlsplit(socket.url).query
        sockets.append(socket)
        socket.on('framereceived',received)
    page.on('websocket',opened)
    return sockets,events


def is_stock(payload,vid,stock):
    if not isinstance(payload,str):return False
    try:event=json.loads(payload)
    except ValueError:return False
    return event.get('tipo')=='stock.actualizado' and event.get('variante_id')==vid and event.get('stock')==stock


def open_stock(page,sku):
    menu(page);page.get_by_role('link',name='Existencias',exact=True).click()
    page.get_by_label('SKU o identificador',exact=True).fill(sku)
    page.get_by_role('button',name='Consultar variante',exact=True).click()
    expect(page.locator('#stock-sku')).to_have_text(sku)


def replenish(page,vid):
    page.get_by_label('Operación',exact=True).select_option('reposiciones')
    page.get_by_label('Cantidad',exact=True).fill('1')
    page.get_by_role('button',name='Revisar cambio',exact=True).click()
    dialog=page.get_by_role('dialog',name='Confirmar reposición',exact=True)
    with page.expect_response(lambda r:r.request.method=='POST' and urlsplit(r.url).path==f'/variantes/{vid}/reposiciones') as result:
        dialog.get_by_role('button',name='Confirmar cambio',exact=True).click()
    assert result.value.status==200
    expect(dialog).to_be_hidden()
    return result.value.json()['stock']


def test_two_sessions_receive_stock_and_preserve_draft(browser_environment,operator,observer_account,chromium_browser):
    env=browser_environment;api=operator['api'];vid=operator['variant_id']
    variant=api.get(f'/variantes/{vid}').json();before=variant['stock'];applied=0
    sender_context=chromium_browser.new_context(viewport={'width':1366,'height':900},locale='es-ES')
    observer_context=chromium_browser.new_context(viewport={'width':375,'height':812},locale='es-ES')
    sender=sender_context.new_page();observer=observer_context.new_page()
    sender_sockets,sender_events=observe(sender)
    observer_sockets,observer_events=observe(observer)
    try:
        sender.goto(env.url+'/app/');assert login(sender,operator).status==200
        expect(sender.get_by_role('heading',name='Hola, Operador.',exact=True)).to_be_visible()
        observer.goto(env.url+'/app/');assert login(observer,observer_account).status==200
        expect(observer.get_by_role('heading',name='Hola, Observador.',exact=True)).to_be_visible()
        expect(sender.locator('#live-status')).to_have_text('Tiempo real conectado',timeout=10000)
        expect(observer.locator('#live-status')).to_have_text('Tiempo real conectado',timeout=10000)
        assert sender.evaluate('document.visibilityState')=='visible'
        assert observer.evaluate('document.visibilityState')=='visible'
        assert sender_sockets and observer_sockets
        open_stock(sender,variant['sku'])
        expect(sender.locator('#stock-current')).to_have_text(str(before))
        menu(observer);observer.get_by_role('link',name='Catálogo',exact=True).click()
        expect(observer.locator('#catalog-status')).to_have_text('Catálogo actualizado.')
        row=observer.locator('#catalog-cards tbody tr').filter(has_text=variant['sku'])
        expect(row.locator('td').nth(3)).to_have_text(str(before))
        with observer_sockets[-1].expect_event('framereceived',predicate=lambda payload:is_stock(payload,vid,before+1),timeout=10000):
            assert replenish(sender,vid)==before+1
            applied+=1
        expect(observer.locator('#live-events')).to_contain_text(f'Variante #{vid}.',timeout=8000)
        expect(row.locator('td').nth(3)).to_have_text(str(before+1),timeout=8000)
        # Un evento real en ambas sesiones, con el mismo identificador de dominio.
        first_a=next(e for e in sender_events if e['tipo']=='stock.actualizado' and e['stock']==before+1 and e['variante_id']==vid)
        first_b=next(e for e in observer_events if e['tipo']=='stock.actualizado' and e['stock']==before+1 and e['variante_id']==vid)
        assert first_a['id']==first_b['id']
        open_stock(observer,variant['sku'])
        expect(observer.locator('#stock-current')).to_have_text(str(before+1))
        observer.get_by_label('Cantidad',exact=True).fill('2')
        observer.get_by_role('button',name='Revisar cambio',exact=True).click()
        draft=observer.get_by_role('dialog',name='Confirmar reposición',exact=True)
        expect(draft).to_be_visible()
        draft_summary=draft.locator('#stock-confirm-summary').inner_text()
        with observer_sockets[-1].expect_event('framereceived',predicate=lambda payload:is_stock(payload,vid,before+2),timeout=10000):
            assert replenish(sender,vid)==before+2
            applied+=1
        expect(observer.locator('#live-pending')).to_be_visible(timeout=8000)
        expect(draft).to_be_visible()
        expect(draft.locator('#stock-confirm-summary')).to_have_text(draft_summary)
        expect(observer.locator('#stock-quantity')).to_have_value('2')
        expect(observer.locator('#stock-current')).to_have_text(str(before+1))
        # Descartar el borrador; no confirmar la reposición de la pantalla observadora.
        draft.get_by_role('button',name='Cancelar',exact=True).click()
        observer.get_by_label('Cantidad',exact=True).fill('')
        observer.get_by_role('heading',name='Existencias.',exact=True).click()
        observer.get_by_role('button',name='Actualizar datos',exact=True).click()
        expect(observer.locator('#stock-current')).to_have_text(str(before+2),timeout=8000)
        expect(observer.locator('#live-pending')).to_be_hidden()
        assert api.get(f'/variantes/{vid}').json()['stock']==before+2
        for page,name in [(sender,'websocket-emisor.png'),(observer,'websocket-observador.png')]:
            page.screenshot(path=str(env.output/name),full_page=True)
            env.report.setdefault('screenshots',[]).append(name)
        env.report['websocket_browser_checks']={'independent_accounts':True,'independent_contexts':True,'same_stock_event_received':True,'catalog_refreshed':True,'draft_preserved':True,'pending_notice':True,'manual_refresh_after_discard':True,'auth_frames_saved':False}
    finally:
        sender_context.close();observer_context.close()
        if applied:
            restored=api.post(f'/variantes/{vid}/ajustes',json={'cantidad':-applied})
            assert restored.status_code==200 and restored.json()['stock']==before
