"""Optional real Chromium acceptance on a temporary test fixture (not native OCR)."""
import tempfile,threading,os
from pathlib import Path
from playwright.sync_api import sync_playwright
from preview_v17.test_workflow import image,fake,decision
from preview_v17.cli import run_scan
from preview_v18.test_workflow import resolve,real_scope,DAY
from preview_v18 import workflow as w
from preview_v19.workspace import create,COST_FIELDS
from preview_v19.panel import Server
import json

def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);photo=p/'source.png';photo.write_bytes(image());out=p/'scan';scan=run_scan([photo],out,development=True,recognizer=fake);folder=out/scan[0]['folder'];(folder/'review.csv').write_text(decision(json.loads((folder/'scan.json').read_text())))
        ws=create(p/'project',[folder],100);s=ws.load();row=s['lot']['rows'][0];fields=resolve({k:row[k] for k in (*w.FIELDS,'status','duplicate_of')});server=Server(ws);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));base='http://'+server.host
                page.goto(base);page.get_by_role('link',name='Sprawdź',exact=True).click();assert page.locator('img').count()==1
                for k,v in fields.items():
                    loc=page.locator(f'[name="{k}"]')
                    if k in ('package','condition','status','duplicate_of'):loc.select_option(v)
                    else:loc.fill(v)
                page.locator('[name=confirm]').check();page.get_by_role('button',name='Zapisz nową rewizję').click();assert ws.load()['revision']==1;print('PASS: rzeczywisty formularz wariantu w Chromium, viewport 390 px')
                page.get_by_role('link',name='Wklej wyniki').click();page.locator('[name=raw]').fill(real_scope());page.get_by_role('button',name='Sprawdź wiersze').click();page.locator('[name=selected][value="2"]').check();page.locator('[name=selected][value="10"]').check();page.locator('[name=confirm]').check();page.get_by_role('button',name='Zapisz raport do scenariusza').click();assert ws.load()['reports'][0]['review']['weighted_mean_item_eur']=='4.53';print('PASS: rzeczywisty formularz wklejania i wyboru wierszy')
                for k in COST_FIELDS:page.locator(f'[name="{k}"]').fill('0')
                page.locator('[name=as_of]').fill(DAY);page.get_by_role('button',name='Oblicz scenariusz').click();assert 'ZABLOKOWANY' in page.locator('body').inner_text();print('PASS: wycena w przeglądarce, brak pełnego pułapu')
                page.get_by_role('link',name='Kolekcja',exact=True).click();page.locator('[name=target]').select_option('0');page.locator('form').filter(has_text='Starsza rewizja').locator('[name=confirm]').check();page.get_by_role('button',name='Przywróć').click();assert ws.load()['revision']==3 and not ws.load()['reports'];assert not errors;print('PASS: przywrócenie historii, brak błędów JavaScript')
                browser.close()
        finally:server.shutdown();server.server_close();thread.join()
if __name__=='__main__':main()
