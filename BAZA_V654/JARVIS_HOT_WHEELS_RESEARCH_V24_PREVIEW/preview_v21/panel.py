"""V21 local portfolio routes, explicit switch with CSRF rotation."""
import argparse,secrets,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from http.server import HTTPServer
from preview_v20 import panel as old
from preview_v19 import panel as p
from preview_v19.workspace import encode
from preview_v21.portfolio import Portfolio
from verify_release import verify

def form(token,action,body,label):
    return '<form method="post" action="/portfolio/action">'+p.hidden('csrf',token)+p.hidden('action',action)+body+'<button>'+p.e(label)+'</button></form>'

def dashboard(server):
    rows=server.portfolio.summary();t=server.token
    body='<p><a href="/">Otwórz aktywny projekt</a> | <a href="/workbench">Warsztat</a> | <a href="/portfolio.json">Eksport podsumowania JSON</a></p><p>Aktywny projekt: '+p.e(server.ws.path.name)+'</p><p>Obszary i ceny nie potwierdzają fizycznej liczby ani aktualnych transakcji.</p>'
    body+=p.table(['Projekt','Rewizja','Deklaracja','Obszary','Do sprawdzenia','Odrębne','Duplikaty','Raporty','Przełącz'],[[p.e(r['name']),p.e(r['revision']),p.e(r['declared']),p.e(r['areas']),p.e(r['pending']),p.e(r['distinct']),p.e(r['duplicates']),p.e(r['reports']),form(t,'switch',p.hidden('project',r['id']),'Otwórz') if r['id']!=server.active else 'Aktywny'] for r in rows])
    choices=[]
    for r in rows:
        for sc in r['scenarios']:
            choices.append(['<input type="checkbox" name="selected" value="'+p.e(r['id']+':'+sc['id'])+'">',p.e(r['name']),p.e(sc['name']),p.e(str(sc['priced'])+' / '+str(sc['declared'])),'Starsza rewizja' if sc['stale'] else 'Bieżąca'])
    body+='<h2>Porównaj różne kolekcje</h2>'+(form(t,'compare',p.table(['Wybór','Projekt','Scenariusz','Pokrycie cenami','Stan'],choices),'Porównaj') if choices else '<p>Brak zapisanych scenariuszy.</p>')
    return p.layout('JARVIS V21 | Portfel zakupowy',body)

class Handler(old.Handler):
    def do_GET(self):
        path=urlsplit(self.path).path
        if path not in ('/portfolio','/portfolio.json','/'):return super().do_GET()
        try:
            self.guard();s=self.server
            if path=='/portfolio':return self.send(200,dashboard(s))
            if path=='/portfolio.json':return self.send(200,encode(dict(projects=s.portfolio.summary(),verified=False)),'application/json','jarvis-v21-portfolio.json')
            q=parse_qs(urlsplit(self.path).query)
            body=p.home(s.ws,s.ws.load(),s.token,q.get('status',['all'])[0])
            return self.send(200,body.replace('<h1>','<p><a href="/portfolio">Portfel V21</a> | <a href="/workbench">Warsztat V20</a> | Aktywny: '+p.e(s.ws.path.name)+'</p><h1>',1))
        except (ValueError,KeyError,OSError,RuntimeError,PermissionError,TypeError) as ex:self.fail(ex)
    def do_POST(self):
        if self.path!='/portfolio/action':return super().do_POST()
        try:
            self.guard();s=self.server
            if self.headers.get('Origin') not in (None,'http://'+s.host):raise PermissionError('Niedozwolone źródło')
            if self.headers.get_content_type()!='application/x-www-form-urlencoded':raise ValueError('Nieprawidłowy formularz')
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=200000:raise ValueError('Rozmiar formularza')
            q=parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=40)
            if any(len(v)!=1 for k,v in q.items() if k!='selected'):raise ValueError('Powtórzone pole')
            def g(k):return q.get(k,[''])[0]
            if not secrets.compare_digest(g('csrf'),s.token):raise PermissionError('Nieprawidłowy token')
            if g('action')=='compare':return self.send(200,old.comparison(s.portfolio.compare(q.get('selected',[]))).replace('<h1>','<p><a href="/portfolio">Portfel V21</a></p><h1>',1))
            if g('action')!='switch':raise ValueError('Nieznana akcja')
            ws=s.portfolio.get(g('project'));ws.load();s.ws=ws;s.active=g('project');s.token=secrets.token_urlsafe(32)
            self.send_response(303);self.send_header('Location','/');self.end_headers()
        except (ValueError,KeyError,OSError,RuntimeError,PermissionError,TypeError) as ex:self.fail(ex)
class Server(p.Server):
    def __init__(self,portfolio,port=0):
        self.portfolio=portfolio;self.active=next(iter(portfolio.projects));self.ws=portfolio.get(self.active);self.token=secrets.token_urlsafe(32);HTTPServer.__init__(self,('127.0.0.1',port),Handler)
def main():
    a=argparse.ArgumentParser();a.add_argument('projects',nargs='+');a.add_argument('--port',type=int,default=0);args=a.parse_args();verify(Path(__file__).resolve().parents[1])
    with Server(Portfolio(args.projects),args.port) as server:
        print('Otwórz w Chrome: http://'+server.host+'/portfolio',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,RuntimeError,KeyError,TypeError) as ex:print('Błąd:',ex,file=sys.stderr);sys.exit(2)
