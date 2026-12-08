"""Paginación y CSV descargado por navegador con todos los filtros aplicados."""
import csv
import io
from urllib.parse import parse_qs,urlsplit
import pytest
pytest.importorskip("playwright.sync_api",reason="Instalar herramientas e2e")
from playwright.sync_api import expect
from e2e.test_browser_smoke import login,menu


def change_list(page,action,customer=None):
    def matches(response):
        parts=urlsplit(response.url)
        return response.request.method=='GET' and parts.path=='/pedidos' and (customer is None or parse_qs(parts.query).get('cliente_id')==[str(customer)])
    with page.expect_response(matches) as response:
        action()
    assert response.value.status==200
    result=response.value.json()
    expect(page.locator('#orders-status')).to_have_text('Pedidos actualizados.')
    expect(page.locator('#order-list-body tr')).to_have_count(len(result['items']))
    return result


def download_csv(page,output):
    with page.expect_download() as downloaded:
        page.get_by_role('button',name='Descargar CSV',exact=True).click()
    download=downloaded.value
    assert download.suggested_filename=='pedidos.csv'
    download.save_as(output)
    raw=output.read_bytes()
    assert raw.startswith(b'\xef\xbb\xbf')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    assert reader.fieldnames==['id','fecha_creacion','cliente_id','cliente_nombre','estado','total']
    return list(reader)


@pytest.mark.parametrize('width,height',[(1366,900),(375,812)],ids=['escritorio','movil'])
def test_pagination_filters_and_full_csv(browser_environment,operator,pagination_data,chromium_browser,width,height):
    env=browser_environment;data=pagination_data;cid=data['customer_id']
    context=chromium_browser.new_context(viewport={'width':width,'height':height},locale='es-ES',timezone_id='UTC',accept_downloads=True)
    page=context.new_page()
    try:
        page.goto(env.url+'/app/');login(page,operator)
        expect(page.get_by_role('heading',name='Hola, Operador.',exact=True)).to_be_visible()
        menu(page);page.get_by_role('link',name='Pedidos',exact=True).click()
        expect(page.locator('#orders-status')).to_have_text('Pedidos actualizados.')
        filters=page.get_by_role('region',name='Filtros de pedidos',exact=True)
        filters.get_by_label('ID de cliente',exact=True).fill(str(cid))
        first=change_list(page,lambda:filters.get_by_role('button',name='Aplicar filtros',exact=True).click(),cid)
        expected=[data['pending_id'],*reversed(data['cancelled_ids'])]
        assert first['total']==12 and [x['id'] for x in first['items']]==expected[:10]
        expect(page.locator('#orders-page')).to_have_text('1 / 2')
        expect(page.get_by_role('button',name='Página anterior de pedidos',exact=True)).to_be_disabled()
        second=change_list(page,lambda:page.get_by_role('button',name='Página siguiente de pedidos',exact=True).click(),cid)
        assert [x['id'] for x in second['items']]==expected[10:]
        expect(page.locator('#orders-page')).to_have_text('2 / 2')
        expect(page.get_by_role('button',name='Página siguiente de pedidos',exact=True)).to_be_disabled()
        assert set(x['id'] for x in first['items']).isdisjoint(x['id'] for x in second['items'])
        previous=change_list(page,lambda:page.get_by_role('button',name='Página anterior de pedidos',exact=True).click(),cid)
        assert [x['id'] for x in previous['items']]==expected[:10]
        larger=change_list(page,lambda:page.get_by_label('Pedidos por página',exact=True).select_option('20'),cid)
        assert larger['total']==12 and len(larger['items'])==12
        expect(page.locator('#orders-page')).to_have_text('1 / 1')
        change_list(page,lambda:page.get_by_label('Pedidos por página',exact=True).select_option('10'),cid)
        filters.get_by_label('Estado',exact=True).select_option('cancelado')
        filtered=change_list(page,lambda:filters.get_by_role('button',name='Aplicar filtros',exact=True).click(),cid)
        assert filtered['total']==11 and len(filtered['items'])==10
        final_page=change_list(page,lambda:page.get_by_role('button',name='Página siguiente de pedidos',exact=True).click(),cid)
        assert len(final_page['items'])==1
        expect(page.locator('#orders-page')).to_have_text('2 / 2')
        target=env.output/f'pedidos-filtrados-{width}.csv'
        rows=download_csv(page,target)
        assert len(rows)==11
        assert [int(r['id']) for r in rows]==list(reversed(data['cancelled_ids']))
        assert all(r['cliente_id']==str(cid) and r['estado']=='cancelado' and r['total']=='49.90' for r in rows)
        assert all(r['cliente_nombre']=='Cliente CSV, Ficticio' for r in rows)
        assert data['pending_id'] not in [int(r['id']) for r in rows]
        assert data['excluded_id'] not in [int(r['id']) for r in rows]
        screenshot=env.output/f'pedidos-pagina-2-{width}.png'
        page.screenshot(path=str(screenshot),full_page=True)
        env.report.setdefault('screenshots',[]).append(screenshot.name)
        filters.get_by_label('Estado',exact=True).select_option('pendiente')
        pending=change_list(page,lambda:filters.get_by_role('button',name='Aplicar filtros',exact=True).click(),cid)
        assert [x['id'] for x in pending['items']]==[data['pending_id']]
        expect(page.locator('#orders-page')).to_have_text('1 / 1')
        filters.get_by_label('Estado',exact=True).select_option('cancelado')
        filters.get_by_label('Desde (hora local)',exact=True).fill('2000-01-01T00:00')
        filters.get_by_label('Hasta (hora local)',exact=True).fill('2000-01-02T00:00')
        empty=change_list(page,lambda:filters.get_by_role('button',name='Aplicar filtros',exact=True).click(),cid)
        assert empty['total']==0
        expect(page.get_by_role('heading',name='No hay pedidos con estos filtros.',exact=True)).to_be_visible()
        assert download_csv(page,env.output/f'pedidos-vacios-{width}.csv')==[]
        cleared=change_list(page,lambda:filters.get_by_role('button',name='Limpiar filtros',exact=True).click())
        assert cleared['total']>=13
        assert data['excluded_id'] in [x['id'] for x in cleared['items']]
        expect(filters.get_by_label('ID de cliente',exact=True)).to_have_value('')
        expect(filters.get_by_label('Desde (hora local)',exact=True)).to_have_value('')
        env.report.setdefault('pagination_csv_checks',[]).append({'viewport':width,'filtered_orders':11,'csv_rows':len(rows),'full_export_from_last_page':True,'empty_export_header_only':True,'customer_state_dates_checked':True})
    finally:
        context.close()
