"""Optional browser acceptance on synthetic data; Playwright needed only for this test."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
import json,sys
from playwright.sync_api import sync_playwright
from app.ui import LocalServer
from tests.test_mvp import PNG,VALUES

def main():
 with TemporaryDirectory() as t:
  root=Path(t);server=LocalServer(root/'catalog.sqlite3',root/'photos');thread=Thread(target=server.serve_forever,daemon=True);thread.start();url=server.url
  try:
   with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':1360,'height':1000},accept_downloads=True);errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto(url);assert page.get_by_role('heading',name='Pulpit').is_visible();assert page.get_by_text('bez połączenia z kontem').is_visible();print('PASS dashboard')
    page.goto(url+'/search');page.locator('[name=q]').fill('Hot Wheels Konvolut');page.locator('[name=max_price]').fill('100');page.get_by_role('button',name='Generuj linki').click();assert '_udhi=100.00' in page.get_by_role('link',name='Aktywne oferty').get_attribute('href');print('PASS search')
    page.goto(url+'/catalog');form=page.locator('form[action="/add-car"]');
    for k,v in VALUES.items():
     field=form.locator(f'[name="{k}"]');field.select_option(v) if k in ('package_condition','car_condition') else field.fill(v)
    form.locator('[name=photo]').set_input_files({'name':'test.png','mimeType':'image/png','buffer':PNG});form.locator('[name=confirmed]').check();form.get_by_role('button').click();assert page.get_by_text('Dodano SKU1').is_visible();assert page.locator('img.thumb').count()==1;assert page.locator('img.thumb').evaluate('(img)=>img.complete && img.naturalWidth===1');page.reload();assert page.get_by_text('SKU1',exact=True).count()==1;print('PASS photo upload, PRG, preview')
    page.goto(url+'/stock');form=page.locator('form[action="/receive"]');
    for k,v in {'lot_id':'LOT','source':'synthetic','purchased_on':'2026-12-01','purchase':'3','inbound':'1','other':'0'}.items(): form.locator(f'[name={k}]').fill(v)
    form.locator('[name=skus]').check();form.get_by_role('button').click();assert page.get_by_text('Przyjęto kolekcję').is_visible();assert page.get_by_text('4.00',exact=True).is_visible();print('PASS collection and cost')
    page.goto(url+'/prices');form=page.locator('form[action="/comp"]');form.locator('[name=sku]').select_option('SKU1');form.locator('[name=kind]').select_option('active');form.locator('[name=evidence]').select_option('manual_listing')
    for k,v in {'record_id':'C1','item_price':'10','shipping':'2','event_date':'2026-12-02','source_url':'https://www.ebay.de/itm/TEST01','source_note':'synthetic fixture only'}.items():form.locator(f'[name={k}]').fill(v)
    form.locator('[name=confirmed]').check();form.get_by_role('button').click();assert page.get_by_text('Zapisano porównanie').is_visible();form=page.locator('form[action="/compare"]');form.locator('[name=sku]').select_option('SKU1');form.locator('[name=as_of]').fill('2026-12-07');form.get_by_role('button').click();assert page.get_by_text('Wynik porównania').is_visible();assert '10.00' in page.locator('pre').first.inner_text();print('PASS comparisons')
    page.goto(url+'/drafts');form=page.locator('form[action="/batch"]');form.locator('[name=skus]').check();form.locator('[name=price_SKU1]').fill('10');form.locator('[name=source_SKU1]').fill('synthetic');form.locator('[name=note_SKU1]').fill('Fiktiver Testzustand');form.locator('[name=review_SKU1]').check();form.get_by_role('button').click();assert page.get_by_text('Zapisano szkice lokalne').is_visible();form=page.locator('form[action="/export"]');form.locator('[name=skus]').check()
    with page.expect_download() as di:form.get_by_role('button').click()
    content=json.loads(Path(di.value.path()).read_text());assert content['publish_permitted'] is False;assert content['drafts'][0]['title'].startswith('Hot Wheels');print('PASS draft download, no publish')
    form=page.locator('form[action="/listed"]');form.locator('[name=sku]').select_option('SKU1');form.locator('[name=listing_id]').fill('TESTLIST');form.locator('[name=listed_on]').fill('2026-12-02');form.locator('[name=confirmed]').check();form.get_by_role('button').click();assert page.get_by_text('Zapisano istniejącą ofertę').is_visible()
    page.goto(url+'/sales');form=page.locator('form[action="/sale"]');form.locator('[name=sku]').select_option('SKU1')
    for k,v in {'line_id':'LINE','sold_on':'2026-12-03','source':'synthetic','item_revenue':'10','buyer_shipping':'2','fees':'1','shipping':'2','packing':'0.50','other':'0'}.items():form.locator(f'[name={k}]').fill(v)
    form.locator('[name=confirmed]').check();form.get_by_role('button').click();assert page.get_by_text('Zapisano sprzedaż').is_visible();assert page.get_by_text('4.50 EUR',exact=True).is_visible();print('PASS recorded profit')
    form=page.locator('form[action="/adjust"]');form.locator('[name=line_id]').select_option('LINE');
    for k,v in {'adjustment_id':'REF','event_on':'2026-12-04','source':'synthetic','refund':'12','fee_credit':'1','other':'0'}.items():form.locator(f'[name={k}]').fill(v)
    form.locator('[name=confirmed]').check();form.get_by_role('button').click();assert page.get_by_text('Zapisano korektę').is_visible();form=page.locator('form[action="/return"]');form.locator('[name=line_id]').select_option('LINE');
    for k,v in {'event_id':'EV','event_on':'2026-12-04','source':'synthetic','new_sku':'RETURN1'}.items():form.locator(f'[name={k}]').fill(v)
    form.locator('[name=confirmed]').check();form.get_by_role('button').click();assert page.get_by_text('Zwrócona sztuka zapisana pod nowym SKU').is_visible();assert page.get_by_text('-2.50 EUR',exact=True).is_visible();print('PASS full refund and returned inventory')
    page.goto(url);page.screenshot(path='reports/UI_DEMO_SYNTHETIC.png',full_page=True);assert not errors;browser.close()
   for headers in [{'Host':'evil.example'},{'Origin':'https://evil.example'},{'Content-Type':'application/x-www-form-urlencoded'}]:
    req=Request(url+'/receive',data=b'csrf=invalid',headers=headers,method='POST')
    try:urlopen(req);raise AssertionError('Expected 403')
    except HTTPError as e:assert e.code==403,e.code
   print('PASS cross-origin / invalid Host / CSRF rejection')
  finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
