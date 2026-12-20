"""Isolated end-to-end acceptance through actual loopback HTTP, no eBay access."""
import html,json,re,tempfile,threading,uuid
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from . import device_check,offer_analysis
from .ui import LocalServer,Data

DAY='2026-12-08'
ID='123456789012'
COSTS=dict(other='0',fee_percent='10',fee_fixed_per_order='0',packing_per_order='0.30',outbound_per_order='0',target_profit='0')

def field(body,name):
    m=re.search(r'<textarea\b[^>]*\bname="'+re.escape(name)+r'"[^>]*>(.*?)</textarea>',body,re.S)
    if not m:raise ValueError('Brak pola '+name)
    return html.unescape(m.group(1))

def run(root=None):
    root=Path(root or Path(__file__).resolve().parents[1]);report={'device':device_check.report(),'checks':[],'synthetic':True,'external_network_used':False,'m1_ocr_tested':False,'business_database_used':False}
    def check(name,condition):
        report['checks'].append({'name':name,'ok':bool(condition)})
        if not condition:raise ValueError('Nieudany test: '+name)
    if not report['device']['release']['ok']:
        report.update(ok=False,error='Błąd integralności wydania');return report
    try:
        with tempfile.TemporaryDirectory(prefix='jarvis-research-acceptance-') as tmp:
            p=Path(tmp);server=LocalServer(p/'test.db',p/'photos');thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                opener=build_opener(ProxyHandler({}));base=server.url
                def request(action,fields=None,upload=None,expected=200):
                    if fields is None:req=Request(base+action)
                    else:
                        fields={'csrf':server.csrf,**fields};headers={'Origin':base}
                        if upload is None: data=urlencode(fields,doseq=True).encode();headers['Content-Type']='application/x-www-form-urlencoded'
                        else:
                            boundary='jarvis'+uuid.uuid4().hex;data=b''
                            for k,v in fields.items():
                                data+=f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                            data+=f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="demo.json"\r\nContent-Type: application/json\r\n\r\n'.encode()+upload+f'\r\n--{boundary}--\r\n'.encode();headers['Content-Type']='multipart/form-data; boundary='+boundary
                        req=Request(base+action,data=data,headers=headers)
                    try:r=opener.open(req,timeout=10)
                    except HTTPError as exc:r=exc
                    with r:
                        if r.status!=expected:raise ValueError(f'{action}: HTTP {r.status}, oczekiwano {expected}')
                        return r.read(),r.headers
                raw=(root/'examples/V12_DEMO_CLIP.txt').read_text();session=(root/'examples/V12_DEMO_SESSION.json').read_bytes()
                f=dict(raw=raw,as_of=DAY,reference_on=DAY,max_unit='2',min_qty='2',max_age='7')
                b,_=request('/finder-clip',f);check('import oferty',ID in b.decode() and '69.99' in b.decode())
                b,_=request('/finder-clip-screen',dict(f,selected=ID,confirmed='yes'));tsv=field(b.decode(),'rows');check('przesiew kosztu sztuki','0.80' in b.decode())
                a=dict(rows=tsv,item_id=ID,as_of=DAY,days='90',sell_percent='100',discount_percent='0',confirmed='yes',**COSTS)
                b,_=request('/offer-analysis-create',a,session);packet=field(b.decode(),'packet');validated=offer_analysis.load(packet.encode());c=validated['coverage'];check('pokrycie i blokada pułapu',(c['declared_quantity'],c['priced'],c['without_price'],c['full_collection_ceiling_eur'])==(100,2,98,None) and c['unit_purchase_cost']=='0.80' and validated['snapshot']['result']['coverage']['subtotal']=='9.06')
                b,h=request('/offer-analysis-export',dict(packet=packet));check('eksport i ponowne otwarcie',h.get('Content-Disposition','').startswith('attachment') and offer_analysis.load(b)==validated and offer_analysis.load(field(request('/offer-analysis-load',{},b)[0].decode(),'packet').encode())==validated)
                request('/offer-analysis-create',dict(a,as_of='2026-12-20'),session,400);request('/offer-analysis-create',dict(a,confirmed=''),session,400);bad=json.loads(packet);bad['coverage']['priced']=100;request('/offer-analysis-load',{},json.dumps(bad).encode(),400)
                d=Data(p/'test.db',p/'photos')
                try:check('odmowy i brak zapisu biznesowego',not d.catalog.all() and not d.opportunities.all() and not d.stock.all())
                finally:d.close()
                report['example']=dict(quantity=100,priced=2,unpriced=98,subtotal='9.06',unit_cost='0.80',full_ceiling=None)
            finally:server.shutdown();server.server_close();thread.join(timeout=5)
        report['ok']=True
    except (ValueError,OSError,KeyError,TypeError) as exc:report.update(ok=False,error=str(exc))
    return report

if __name__=='__main__':
    import sys
    result=run();print(json.dumps(result,ensure_ascii=False,indent=2));sys.exit(0 if result['ok'] else 1)
