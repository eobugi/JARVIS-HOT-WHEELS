"""Single local browser panel. No remote requests; external eBay links only on click."""
import argparse,html,json,base64,io,secrets,sys
from pathlib import Path
from urllib.parse import parse_qs,urlsplit,urlencode
from http.server import HTTPServer,BaseHTTPRequestHandler
from datetime import date
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from verify_release import verify
from app.group_photo import open_photo
from preview_v17.cli import run_scan
from preview_v18 import workflow as w
from preview_v19.workspace import Workspace,create,encode,COST_FIELDS

def e(x):return html.escape(str(x),quote=True)
def hidden(k,v):return f'<input type="hidden" name="{e(k)}" value="{e(v)}">'
def inp(k,v='',kind='text'):return f'<input name="{e(k)}" type="{kind}" value="{e(v)}">'
def label(t,body):return f'<label>{e(t)}{body}</label>'
def select(k,v,options):return '<select name="'+e(k)+'">'+''.join(f'<option value="{e(x)}"'+(' selected' if x==v else '')+'>'+e(t)+'</option>' for x,t in options)+'</select>'
def form(s,token,action,body,button):return '<form method="post" action="/action">'+hidden('csrf',token)+hidden('revision',s['revision'])+hidden('action',action)+body+'<button>'+e(button)+'</button></form>'
def table(headers,rows):return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+e(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+x+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def link(url,t):return '<a rel="noreferrer noopener" href="'+e(url)+'" target="_blank">'+e(t)+'</a>'
def layout(title,body):return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'+e(title)+'</title><style>body{font:16px system-ui;margin:auto;max-width:1050px;padding:1rem;background:#f4f6f9;color:#142238}section,form{background:white;border:1px solid #d5dbe5;border-radius:10px;padding:1rem;margin:1rem 0}nav a{margin-right:1rem}label{display:block;margin:.6rem 0}input:not([type=checkbox]),select,textarea{display:block;box-sizing:border-box;width:100%;padding:.55rem;border:1px solid #98a6bb;border-radius:5px;font:inherit}button{padding:.6rem 1rem;background:#193e68;color:white;border:0;border-radius:6px;font:inherit}td,th{padding:.5rem;text-align:left;border-bottom:1px solid #d5dbe5;vertical-align:top}.scroll{overflow:auto}img{max-width:100%;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere}.warn{color:#8b3519}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:.5rem}a{color:#154c85}</style><nav><a href="/">Kolekcja</a><a href="/#market">Ceny</a><a href="/#forecast">Wycena</a><a href="/export">Eksport JSON</a></nav><h1>'+e(title)+'</h1><p class="warn">PREVIEW | lokalne planowanie, bez automatycznego potwierdzenia wariantu, ceny lub liczby sztuk.</p>'+body+'</html>'

def getrow(s,id):
    r=next((r for r in s['lot']['rows'] if r['id']==id),None)
    if r is None:raise ValueError('Nieznany obszar')
    return r

def home(ws,s,token,filter_status="all"):
    lot=s['lot'];rows=lot['rows'];v=w.valuation(lot,s['reports'],date.today().isoformat());q=w.queue(lot)
    body=f'<section><h2>Projekt · rewizja {s["revision"]}</h2><p>Deklarowane sztuki: {lot["declared_quantity"]} | Obszary etykiet: {len(rows)} | Ręcznie określone odrębne sztuki: {v["distinct"]} | Ceny dostępne w scenariuszu: {v["priced"]}</p><p>Niepotwierdzona fizyczna liczba sztuk. '+('Część OCR podstawiona testowo.' if v['contains_mock_ocr'] else 'Raporty oznaczone jako natywne OCR.')+'</p></section>'
    if filter_status not in ('all','pending','distinct','duplicate','not_car'):raise ValueError('Nieznany filtr')
    info={};photo_ids={}
    for i,src in enumerate(lot['source_evidence'],1):
        photo_ids[src['photo']]=i;report=w.load(w.read(ws.path/'sources'/src['photo']/'scan.json',16*1024*1024),16*1024*1024)
        info.update({r['id']:r for r in report['labels']})
    body+='<section><p>Filtr: '+ ' | '.join('<a href="/?status='+k+'">'+e(v)+'</a>' for k,v in [('all','Wszystkie'),('pending','Do sprawdzenia'),('distinct','Odrębne'),('duplicate','Powtórzenia'),('not_car','Wykluczone')])+'</p>'
    body+=table(['Zdjęcie / ID','Sugestia OCR (niepotwierdzona)','Nazwa w arkuszu','Status','Działanie'],[[e(str(photo_ids[r['photo']])+' / '+r['id'][-5:]),e(info.get(r['id'],{}).get('name') or 'Brak'),e(r['casting'] or 'Nieznana'),e(r['status']),'<a href="/row?'+urlencode({'id':r['id']})+'">Sprawdź</a>'] for r in rows if filter_status=='all' or r['status']==filter_status])+'</section>'
    body+='<section id="market"><h2>Badanie cen sprzedaży</h2><p>Wklej dane z eBay Produktrecherche. Link sprzedanych ofert nie jest dowodem ceny transakcyjnej.</p>'+table(['Model / kod','Sztuki','eBay','Dane'],[[e(r['model']+' / '+r['code']),e(r['quantity']),link(r['sold'],'Sprzedane')+' '+link(r['active'],'Aktywne'),'<a href="/research?'+urlencode({'sku':r['sku']})+'">Wklej wyniki</a>'] for r in q])
    for r in s['reports']:body+=form(s,token,'remove',hidden('sku',r['sku'])+e(r['sku'])+' | '+e(r['review']['weighted_mean_item_eur'])+' EUR (agregat) '+label('Potwierdzam usunięcie z bieżącej wersji <bez usuwania historii>','<input type="checkbox" name="confirm" value="yes">'),'Usuń raport')
    body+='</section><section id="forecast"><h2>Scenariusz zakupu</h2><p>Wypełnij wszystkie koszty, także zero, jeżeli dany koszt nie występuje. Prowizja jest Twoim założeniem. Wyniki przed podatkiem.</p>'
    names=dict(zip(COST_FIELDS,['Zakup EUR','Dojazd lub przesyłka EUR','Inne koszty EUR','Prowizja %','Opłata stała na zamówienie EUR','Opakowanie na zamówienie EUR','Wysyłka na zamówienie EUR','Docelowy zysk EUR']))
    body+=form(s,token,'forecast','<div class="grid">'+''.join(label(names[k],inp(k)) for k in COST_FIELDS)+label('Data analizy',inp('as_of',date.today().isoformat(),'date'))+label('Dni',inp('days','90','number'))+label('Zakładany odsetek sprzedanych %',inp('sell_percent','100'))+label('Obniżka ceny %',inp('discount_percent','0'))+'</div>','Oblicz scenariusz')+'</section>'
    if s['revision']>0:body+=form(s,token,'restore',label('Starsza rewizja',select('target','0',[(str(i),str(i)) for i in range(s['revision'])]))+label('Potwierdzam przywrócenie jako nową rewizję','<input type="checkbox" name="confirm" value="yes">'),'Przywróć')
    return layout('JARVIS V19 | Kolekcja',body)

def rowpage(ws,s,token,id):
    r=getrow(s,id);folder=ws.path/'sources'/r['photo'];p=next(x for x in folder.iterdir() if x.name in ('source.jpg','source.png','source.webp'));im=open_photo(w.read(p,12*1024*1024));l,t,a,b=r['box'];ww,hh=im.size
    crop=im.crop((max(0,int((l-.06)*ww)),max(0,int((t-.12)*hh)),min(ww,int((a+.06)*ww)+1),min(hh,int((b+.06)*hh)+1)));crop.thumbnail((1000,700));f=io.BytesIO();crop.save(f,'JPEG',quality=90)
    scan=w.load(w.read(folder/'scan.json',16*1024*1024),16*1024*1024);source=next((x for x in scan['labels'] if x['id']==id),{})
    body='<section><img alt="Wycinek etykiety" src="data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()+'"><p><a href="/photo?'+urlencode({'id':id})+'" target="_blank" rel="noopener">Całe zdjęcie źródłowe</a></p><p>OCR: '+e(source.get('text','Obszar ręczny'))+' | Sugestia OCR: '+e(source.get('name',''))+' | Wcześniejsza decyzja: '+e(r['reviewed_name'])+'</p></section>'
    options=next((x['options'] for x in w.variant_options(s['lot']) if x['id']==id),[])
    if options:body+='<details><summary>Lokalne wskazówki wariantów (niepotwierdzone)</summary><pre>'+e(json.dumps(options,ensure_ascii=False,indent=2))+'</pre></details>'
    names=dict(zip(w.FIELDS,['Model','Seria','Rok wydania','Kod Mattel','Wariant','Kolor','Opakowanie','Stan auta','Notatka i źródło dowodu']))
    content=hidden('id',id)+'<div class="grid">'
    for k in w.FIELDS:
        opts={'package':['','sealed','opened','loose','damaged'],'condition':['','new','used','damaged']}.get(k)
        content+=label(names[k],select(k,r[k],[(x,x or 'Wybierz') for x in opts]) if opts else inp(k,r[k]))
    content+=label('Status',select('status',r['status'],[('pending','Do sprawdzenia'),('distinct','Odrębna sztuka, pełny wariant'),('duplicate','Ta sama fizyczna sztuka'),('not_car','Nie jest samochodzikiem')]))+label('Jeśli powtórzenie, wskazanie odrębnej sztuki',select('duplicate_of',r['duplicate_of'],[('','Brak')]+[(x['id'],x['casting']+' '+x['id'][-5:]) for x in s['lot']['rows'] if x['status']=='distinct' and x['id']!=id]))+'</div>'+label('Ręcznie sprawdziłem dowody dla zmiany statusu','<input type="checkbox" name="confirm" value="yes">')
    return layout('Przegląd '+id[-5:],body+form(s,token,'edit',content,'Zapisz nową rewizję'))

def researchpage(s,token,sku,raw=None):
    r=next((r for r in w.queue(s['lot']) if r['sku']==sku),None)
    if not r:raise ValueError('Brak wariantu w kolejce')
    body='<p>'+e(r['model']+' / '+r['code'])+'</p>'
    if raw is None:return layout('Produktrecherche',body+form(s,token,'preview',hidden('sku',sku)+label('Wklej pełny raport wraz z zakresem dat i rynkiem','<textarea name="raw" rows="12"></textarea>'),'Sprawdź wiersze'))
    data=w.research(s['lot'],sku,raw);body+='<p>Wiersze dostępne: '+e(data['selectable'])+' | Niemcy: '+e(data['germany_only'])+'</p>'
    rows=[]
    for x in data['rows']:
        cb='' if x['blocked'] else '<input type="checkbox" name="selected" value="'+e(x['index'])+'">'
        rows.append([cb,e(x['title']),e(x['price']),e(x['quantity']),e(x['last_sale']),e('; '.join(x['reasons']))])
    content=hidden('sku',sku)+hidden('raw',raw)+table(['Wybór','Tytuł','EUR','Szt.','Ostatnia sprzedaż','Blokady'],rows)+label('Potwierdzam zgodność wariantu, stanu i ceny wybranych wierszy','<input type="checkbox" name="confirm" value="yes">')
    return layout('Weryfikacja sprzedaży',body+form(s,token,'report',content,'Zapisz raport do scenariusza'))

def forecastpage(ws,s,params):
    r=ws.forecast(s,params);v=r['coverage'];f=r['forecast'];body='<section><h2>Wynik warunkowy</h2><p>Pokrycie cenami: '+e(v['priced'])+' / '+e(v['declared_quantity'])+' | Brak cen: '+e(v['unpriced_quantity'])+'</p><p>Przychód scenariusza: '+e(f['gross_eur'])+' EUR | Zysk przed podatkiem: '+e(f['profit_before_tax_eur'])+' EUR</p><p>Częściowy pułap: '+e(r['partial_ceiling_eur'] if r['partial_ceiling_eur'] is not None else 'Brak')+' | Pełny pułap: '+e(r['full_ceiling_eur'] if r['full_ceiling_eur'] is not None else 'ZABLOKOWANY')+'</p><p>Brak potwierdzenia cen, fizycznej liczby i niezależności transakcji. Nie jest rekomendacją zakupu.</p></section><details><summary>Pełny raport z założeniami</summary><pre>'+e(encode(dict(result=r,inputs=params,revision=s['revision'])).decode())+'</pre></details>'
    return layout('Wycena kolekcji',body)

class Server(HTTPServer):
    def __init__(self,ws,port=0):
        self.ws=ws;self.token=secrets.token_urlsafe(32);super().__init__(('127.0.0.1',port),Handler)
    @property
    def host(self):return '127.0.0.1:'+str(self.server_port)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send(self,status,body,kind='text/html; charset=utf-8',download=None):
        if isinstance(body,str):body=body.encode()
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if download:self.send_header('Content-Disposition','attachment; filename="'+download+'"')
        self.end_headers();self.wfile.write(body)
    def guard(self):
        if self.headers.get('Host')!=self.server.host:raise PermissionError('Niedozwolony host')
    def fail(self,ex):self.send(403 if isinstance(ex,PermissionError) else 400,layout('Błąd', '<p>'+e(ex)+'</p><p><a href="/">Wróć do kolekcji</a></p>'))
    def do_GET(self):
        try:
            self.guard();u=urlsplit(self.path);q=parse_qs(u.query);ws=self.server.ws;s=ws.load();t=self.server.token
            if u.path=='/':return self.send(200,home(ws,s,t,q.get('status',['all'])[0]))
            if u.path=='/row':return self.send(200,rowpage(ws,s,t,q['id'][0]))
            if u.path=='/research':return self.send(200,researchpage(s,t,q['sku'][0]))
            if u.path=='/export':return self.send(200,encode(s),'application/json','jarvis-v19-revision.json')
            if u.path=='/photo':
                r=getrow(s,q['id'][0]);folder=ws.path/'sources'/r['photo'];p=next(x for x in folder.iterdir() if x.name in ('source.jpg','source.png','source.webp'));return self.send(200,w.read(p,12*1024*1024),{'source.jpg':'image/jpeg','source.png':'image/png','source.webp':'image/webp'}[p.name])
            self.send(404,'Brak strony','text/plain; charset=utf-8')
        except (ValueError,KeyError,OSError,RuntimeError,PermissionError,TypeError) as ex:self.fail(ex)
    def do_POST(self):
        try:
            self.guard()
            if self.path!='/action' or self.headers.get('Origin') not in (None,'http://'+self.server.host):raise PermissionError('Niedozwolone źródło')
            if self.headers.get_content_type()!='application/x-www-form-urlencoded':raise ValueError('Nieprawidłowy formularz')
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=2_000_000:raise ValueError('Za duży lub pusty formularz')
            p=parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=1000)
            if any(len(v)!=1 for k,v in p.items() if k!='selected'):raise ValueError('Powtórzone pole')
            def g(k,default=''):return p.get(k,[default])[0]
            if not secrets.compare_digest(g('csrf'),self.server.token):raise PermissionError('Nieprawidłowy token')
            ws=self.server.ws;s=ws.load();rev=int(g('revision'));a=g('action');confirm=g('confirm')=='yes'
            if rev!=s['revision']:raise ValueError('Nieaktualny formularz. Odśwież panel.')
            if a=='edit':
                keys=(*w.FIELDS,'status','duplicate_of')
                if any(k not in p for k in keys):raise ValueError('Niepełny formularz')
                ws.edit(rev,g('id'),{k:g(k).strip() for k in keys},confirm)
            elif a=='preview':return self.send(200,researchpage(s,self.server.token,g('sku'),g('raw')))
            elif a=='report':ws.add_report(rev,g('sku'),g('raw'),p.get('selected',[]),confirm)
            elif a=='remove':ws.remove_report(rev,g('sku'),confirm)
            elif a=='restore':ws.restore(rev,int(g('target')),confirm)
            elif a=='forecast':return self.send(200,forecastpage(ws,s,{k:g(k) for k in (*COST_FIELDS,'as_of','days','sell_percent','discount_percent')}))
            else:raise ValueError('Nieznana akcja')
            self.send_response(303);self.send_header('Location','/');self.end_headers()
        except (ValueError,KeyError,OSError,RuntimeError,PermissionError,TypeError) as ex:self.fail(ex)

def main():
    p=argparse.ArgumentParser(description='JARVIS V19 lokalny panel');sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('create');a.add_argument('project',type=Path);a.add_argument('folders',nargs='+',type=Path);a.add_argument('--quantity',type=int,required=True)
    a=sub.add_parser('scan');a.add_argument('project',type=Path);a.add_argument('photos',nargs='+',type=Path);a.add_argument('--quantity',type=int,required=True);a.add_argument('--vocabulary',type=Path);a.add_argument('--development-vocabulary',action='store_true')
    a=sub.add_parser('serve');a.add_argument('project',type=Path);a.add_argument('--port',type=int,default=0)
    args=p.parse_args();verify(ROOT)
    if args.cmd=='create':create(args.project,args.folders,args.quantity);print('Utworzono:',args.project);return
    if args.cmd=='scan':
        with __import__('tempfile').TemporaryDirectory() as d:
            out=Path(d)/'scan';rows=run_scan(args.photos,out,args.vocabulary,args.development_vocabulary);create(args.project,[out/r['folder'] for r in rows],args.quantity)
        print('Utworzono:',args.project);return
    ws=Workspace(args.project);ws.load()
    with Server(ws,args.port) as server:
        print('Otwórz w Chrome: http://'+server.host,flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,RuntimeError,KeyError,TypeError) as ex:print('Błąd:',ex,file=sys.stderr);sys.exit(2)
