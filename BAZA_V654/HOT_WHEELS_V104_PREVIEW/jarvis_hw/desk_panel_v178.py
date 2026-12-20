"""Static Polish operator landing report, no external scripts or action links."""
import html
from pathlib import Path
from .collection_operator_v169 import write_html
from .desk_routes_v175 import ROUTES

LABELS={'stan':'Stan','proby':'Próby alarmów','potwierdzenia':'Potwierdzenia usługi','harmonogram_istnieje':'Istnieje harmonogram','odczyty':'Odczyty','nierozstrzygniety':'Nierozstrzygnięty odczyt','zatrzymany':'Zatrzymany','zrodlo':'Źródło','snapshoty':'Zapisane stany','analizy':'Analizy','liczba_bledow':'Błędy','historyczne':'Dane historyczne','zakres':'Zakres'}
STATES={'odczytano':'Odczytano lokalnie','nie_skonfigurowano':'Nie skonfigurowano','blad_lokalnych_danych':'Błąd lokalnych danych','blad_integralnosci':'Błąd integralności','zgodne':'Sprawdzone pliki zgodne','niezweryfikowane':'Niezweryfikowane'}

def render(report):
    if report.get('schema')!='jarvis-desk-overview-v177' or report.get('siec') is not False or report.get('wysylka') is not False:raise ValueError('Invalid offline report')
    e=lambda x:html.escape(str(x),quote=True)
    def display(v):
        if v is None:return 'Nieznane'
        if type(v) is bool:return 'Tak' if v else 'Nie'
        return STATES.get(v,v) if isinstance(v,str) else v
    groups=[]
    for key,label in [('pliki_odbioru','Gotowość plików'),('alarmy','Alarmy'),('odczyty','Odczyty aukcji'),('katalog','Katalog historyczny')]:
        d=report[key];groups.append('<section><h2>'+label+'</h2><dl>'+''.join('<dt>'+e(LABELS[k])+'</dt><dd>'+e(display(v))+'</dd>' for k,v in d.items() if k in LABELS)+'</dl></section>')
    return '<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>JARVIS: panel operatora</title><style>body{font:16px system-ui;margin:0 auto;padding:20px;max-width:980px;color:#17233c;background:#f3f5f8}section,header{background:white;padding:16px;border:1px solid #d5dce5;border-radius:12px;margin:12px 0}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px}dt{font-weight:bold}dd{margin:0 0 10px;overflow-wrap:anywhere}h2{font-size:19px}</style></head><body><header><h1>JARVIS HOT WHEELS</h1><p><strong>'+e(report['priorytet_M1'])+'</strong></p><p>Odczyt offline. Fizyczne alarmy i dostęp eBay nie są potwierdzone tym raportem.</p></header><main>'+''.join(groups)+'</main><section><h2>Menu terminala (lista informacyjna)</h2><ol>'+''.join('<li>'+e(r.label)+'</li>' for r in ROUTES)+'</ol></section></body></html>'

def save(path,report,*,protected=(),approved=False):
    if approved is not True:raise ValueError('Explicit approval required')
    p=Path(path).resolve()
    for root in protected:
        if root and (p==Path(root).resolve() or Path(root).resolve() in p.parents):raise ValueError('Output in protected directory')
    write_html(path,render(report))
