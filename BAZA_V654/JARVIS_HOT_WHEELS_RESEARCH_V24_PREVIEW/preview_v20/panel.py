"""V20 local browser extensions, reusing V19 routes and protections."""
import argparse,base64,io,json,secrets,sys
from pathlib import Path
from datetime import date
from urllib.parse import parse_qs,urlsplit,urlencode
from http.server import HTTPServer
from PIL import ImageDraw
from preview_v19 import panel as p
from preview_v19.workspace import COST_FIELDS,encode
from preview_v18 import workflow as w
from preview_v20.workspace import Workspace,clone,create,centered,compare,overlap
from app.group_photo import open_photo
from verify_release import verify

PARAMS=(*COST_FIELDS,'as_of','days','sell_percent','discount_percent')
def nav(body):return '<p><a href="/workbench">V20: obszary i scenariusze</a> | <a href="/">Panel kolekcji</a></p>'+body
def form(s,t,a,body,button):return p.form(s,t,a,body,button).replace('action="/action"','action="/v20/action"')
def page(title,body):return p.layout(title,nav(body))
def checkbox(name,title):return p.label(title,'<input type="checkbox" name="'+p.e(name)+'" value="yes">')
def photo(ws,s,id):
    if id not in {x['photo'] for x in s['lot']['source_evidence']}:raise ValueError('Nieznane zdjęcie')
    folder=ws.path/'sources'/id;src=next(x for x in folder.iterdir() if x.name in ('source.jpg','source.png','source.webp'))
    im=open_photo(w.read(src,12*1024*1024));im.thumbnail((640,900));return im.convert('RGB')
def picture(ws,s,id,box=None):
    im=photo(ws,s,id);ww,hh=im.size;d=ImageDraw.Draw(im)
    for r in s['lot']['rows']:
        if r['photo']==id:
            d.rectangle(tuple(round(x*(ww if i%2==0 else hh)) for i,x in enumerate(r['box'])),outline='#ffb000',width=2)
    if box:d.rectangle(tuple(round(x*(ww if i%2==0 else hh)) for i,x in enumerate(box)),outline='#00e3ff',width=3)
    b=io.BytesIO();im.save(b,'JPEG',quality=90);return 'data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode(),ww,hh

def boxpage(ws,s,t,id):
    uri,ww,hh=picture(ws,s,id)
    body=p.hidden('photo',id)+p.label('Szerokość obszaru (% zdjęcia)',p.inp('wp','20','number'))+p.label('Wysokość obszaru (% zdjęcia)',p.inp('hp','8','number'))
    body+='<p>Kliknij środek pominiętej etykiety. Żółte ramki to istniejące obszary. Obraz ma stały rozmiar, przewiń poziomo w razie potrzeby.</p><div class="scroll"><input type="image" name="point" alt="Wybierz środek" src="'+uri+'" width="'+str(ww)+'" height="'+str(hh)+'" style="width:'+str(ww)+'px;height:'+str(hh)+'px;padding:0;border:0;max-width:none;display:block"></div>'
    # Image button submits coordinates; ordinary submit is absent.
    return page('Dodaj obszar',form(s,t,'box_preview',body,'').replace('<button></button>',''))
def preview(ws,s,t,id,box):
    uri,ww,hh=picture(ws,s,id,box);conflict=any(r['photo']==id and overlap(r['box'],box)>=.65 for r in s['lot']['rows'])
    body='<img alt="Podgląd nowej niebieskiej ramki" src="'+uri+'"><p>Nowa ramka nie potwierdza modelu ani sztuki.</p>'
    body+=p.hidden('photo',id)+p.hidden('box',json.dumps(box))+checkbox('confirm','Potwierdzam położenie obszaru')
    if conflict:body+='<p class="warn">Nakładanie na istniejący obszar.</p>'+checkbox('overlap','Sprawdziłem nakładanie i chcę dodać oddzielny obszar')
    return page('Podgląd obszaru',form(s,t,'box_save',body,'Dodaj do przeglądu'))
def workbench(ws,s,t):
    body='<section><h2>Uzupełnij obszary</h2>'+' '.join('<a href="/add?'+urlencode({'photo':x['photo']})+'">Zdjęcie '+str(i)+'</a>' for i,x in enumerate(s['lot']['source_evidence'],1))+'</section>'
    body+=form(s,t,'quantity',p.label('Deklaracja sprzedawcy',p.inp('quantity',s['lot']['declared_quantity'],'number'))+checkbox('confirm','Potwierdzam zmianę deklaracji; liczba fizyczna nadal niepotwierdzona'),'Zapisz deklarację')
    names=dict(zip(COST_FIELDS,['Zakup EUR','Transport EUR','Inne EUR','Prowizja %','Opłata stała EUR','Pakowanie EUR','Wysyłka EUR','Docelowy zysk EUR']))
    body+=form(s,t,'scenario',p.label('Nazwa scenariusza',p.inp('name'))+'<div class="grid">'+''.join(p.label(names[k],p.inp(k)) for k in COST_FIELDS)+p.label('Data analizy',p.inp('as_of',date.today().isoformat(),'date'))+p.label('Dni',p.inp('days','90','number'))+p.label('Sprzedaż %',p.inp('sell_percent','100'))+p.label('Obniżka %',p.inp('discount_percent','0'))+'</div>','Zapisz scenariusz')
    rows=ws.scenarios();body+='<section><h2>Zapisane scenariusze</h2>'
    if rows:
        body+=form(s,t,'compare',p.table(['Wybierz','Nazwa','Rewizja','Stan'],[['<input type="checkbox" name="selected" value="'+r['id']+'">',p.e(r['name']),p.e(r['revision']), 'Starsza rewizja' if r['stale'] else 'Bieżąca'] for r in rows]),'Porównaj wybrane')
        body+='<p><a href="/scenarios.json">Eksport scenariuszy JSON</a></p>'
    else:body+='<p>Brak scenariuszy.</p>'
    return page('JARVIS V20 | Warsztat zakupowy',body+'</section>')
def comparison(result):
    rows=result['rows'];return page('Porównanie scenariuszy','<p>'+p.e(result['warning'])+'</p><p>Wspólna data i horyzont: '+('tak' if result['comparable_horizon'] else 'nie')+'</p>'+p.table(['Projekt / scenariusz','Data / dni','Ceny / sztuki','Zakup EUR','Przychód EUR','Zysk EUR','Pełny pułap EUR','Założenia %','Rewizja'],[[p.e(r['project']+' / '+r['name']),p.e(r['as_of']+' / '+str(r['days'])),p.e(str(r['priced'])+' / '+str(r['declared'])),p.e(r['purchase']),p.e(r['gross']),p.e(r['profit']),p.e(r['full_ceiling'] if r['full_ceiling'] is not None else 'ZABLOKOWANY'),p.e(str(r['sell_percent'])+' / rabat '+str(r['discount_percent'])),p.e(str(r['revision'])+(' (starsza)' if r['stale'] else ''))] for r in rows]))
class Handler(p.Handler):
    def do_GET(self):
        u=urlsplit(self.path)
        if u.path not in ('/','/workbench','/add','/scenarios.json'):return super().do_GET()
        try:
            self.guard();ws=self.server.ws;s=ws.load();t=self.server.token;q=parse_qs(u.query)
            if u.path=='/':return self.send(200,p.home(ws,s,t,q.get('status',['all'])[0]).replace('<h1>','<p><a href="/workbench">Warsztat V20</a></p><h1>',1))
            if u.path=='/workbench':return self.send(200,workbench(ws,s,t))
            if u.path=='/add':return self.send(200,boxpage(ws,s,t,q['photo'][0]))
            return self.send(200,encode(ws.scenarios()),'application/json','jarvis-v20-scenarios.json')
        except (ValueError,KeyError,OSError,RuntimeError,PermissionError,TypeError) as ex:self.fail(ex)
    def do_POST(self):
        if self.path!='/v20/action':return super().do_POST()
        try:
            self.guard()
            if self.headers.get('Origin') not in (None,'http://'+self.server.host):raise PermissionError('Niedozwolone źródło')
            if self.headers.get_content_type()!='application/x-www-form-urlencoded':raise ValueError('Nieprawidłowy formularz')
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=200000:raise ValueError('Rozmiar formularza')
            q=parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=100)
            if any(len(v)!=1 for k,v in q.items() if k!='selected'):raise ValueError('Powtórzone pole')
            def g(k,default=''):return q.get(k,[default])[0]
            if not secrets.compare_digest(g('csrf'),self.server.token):raise PermissionError('Nieprawidłowy token')
            ws=self.server.ws;s=ws.load();t=self.server.token;rev=int(g('revision'));a=g('action');confirm=g('confirm')=='yes'
            if rev!=s['revision']:raise ValueError('Nieaktualny formularz')
            if a=='box_preview':
                id=g('photo');im=photo(ws,s,id);box=centered(int(g('point.x')),int(g('point.y')),*im.size,int(g('wp')),int(g('hp')));return self.send(200,preview(ws,s,t,id,box))
            if a=='box_save':ws.add_box(rev,g('photo'),json.loads(g('box')),confirm,g('overlap')=='yes')
            elif a=='quantity':ws.quantity(rev,int(g('quantity')),confirm)
            elif a=='scenario':ws.save_scenario(rev,g('name'),{k:g(k) for k in PARAMS})
            elif a=='compare':return self.send(200,comparison(compare([(ws,id) for id in q.get('selected',[])])))
            else:raise ValueError('Nieznana akcja')
            self.send_response(303);self.send_header('Location','/workbench');self.end_headers()
        except (ValueError,KeyError,OSError,RuntimeError,PermissionError,TypeError) as ex:self.fail(ex)
class Server(p.Server):
    def __init__(self,ws,port=0):self.ws=ws;self.token=secrets.token_urlsafe(32);HTTPServer.__init__(self,('127.0.0.1',port),Handler)
def main():
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='cmd',required=True)
    c=sub.add_parser('clone');c.add_argument('source');c.add_argument('project')
    c=sub.add_parser('create');c.add_argument('project');c.add_argument('folders',nargs='+');c.add_argument('--quantity',type=int,required=True)
    c=sub.add_parser('serve');c.add_argument('project');c.add_argument('--port',type=int,default=0)
    c=sub.add_parser('compare');c.add_argument('--item',nargs=2,action='append',required=True,metavar=('PROJECT','SCENARIO_ID'));c.add_argument('--html',action='store_true')
    args=a.parse_args();verify(Path(__file__).resolve().parents[1])
    if args.cmd=='clone':clone(args.source,args.project);print('Utworzono kopię V20:',args.project);return
    if args.cmd=='create':create(args.project,args.folders,args.quantity);print('Utworzono:',args.project);return
    if args.cmd=='compare':
        result=compare([(Workspace(path),id) for path,id in args.item]);print(comparison(result) if args.html else encode(result).decode());return
    ws=Workspace(args.project);ws.load();ws.scenario_dir()
    with Server(ws,args.port) as server:
        print('Otwórz w Chrome: http://'+server.host+'/workbench',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,RuntimeError,KeyError,TypeError) as ex:print('Błąd:',ex,file=sys.stderr);sys.exit(2)
