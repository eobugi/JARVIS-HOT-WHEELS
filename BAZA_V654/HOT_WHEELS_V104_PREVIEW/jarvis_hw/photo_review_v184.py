"""Offline visual review worksheet: build, inspect, import. No changes to original OCR."""
import argparse,base64,html,json
from pathlib import Path
from .annotation import html_page,write_html
from .label_enhance_v182 import build,verify
from .transcription_v183 import review
from .workflow import digest,read_input
from .transfer import encoded,write_new
from .rank import Catalog

SCRIPT=r'''
const d=JSON.parse(document.getElementById('payload').textContent);
const $=s=>document.getElementById(s);
$('save').onclick=()=>{
const note=$('note').value.trim(); if(!note){$('status').textContent='Wpisz notatkę o przeglądzie.';return;}
const rows=d.ids.map((id,i)=>({id,state:$('s'+i).value,text:$('s'+i).value==='readable'?$('t'+i).value.trim():null}));
if(rows.some(r=>r.state==='readable'&&!r.text)){$('status').textContent='Brak odczytanego tekstu.';return;}
const a=document.createElement('a'),u=URL.createObjectURL(new Blob([JSON.stringify({schema:'jarvis-human-transcription-v183',bundle_sha256:d.hash,reviewer_note:note,rows},null,2)],{type:'application/json'}));a.href=u;a.download='odczyt-'+d.hash.slice(0,12)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);$('status').textContent='Zapis lokalny, bez automatycznego zatwierdzania.';
};
'''

def page(blob,report,folder):
    b=verify(blob,report,folder);folder=Path(folder);ids=[];parts=[];e=html.escape
    for i,r in enumerate(b['plan']['selected']):
        ids.append(r['id']);imgs=[]
        for f in b['files']:
            if f['region']!=r['id']:continue
            uri='data:image/png;base64,'+base64.b64encode(read_input(folder/f['file'])).decode('ascii')
            imgs.append(f'<figure style="margin:8px 0"><figcaption>{e(f["mode"])}</figcaption><img alt="Wycinek etykiety" src="{uri}"></figure>')
        parts.append(f'<section><h2>{e(r["id"])}</h2>'+''.join(imgs)+f'<label>Stan <select id="s{i}"><option value="unreviewed">Nie sprawdzono</option><option value="readable">Czytelny</option><option value="unreadable">Nieczytelny</option><option value="not_label">Inny napis</option></select></label><label>Dokładny tekst <input id="t{i}" maxlength="200" autocomplete="off"></label></section>')
    body='<p>Wycinki tekstowe, nie liczba aut. Wpisz tylko to, co faktycznie widać. Nie zgaduj z katalogu. Zmiana kontrastu nie przywraca brakujących szczegółów.</p>'+''.join(parts)+'<label>Notatka operatora <input id="note" maxlength="500"></label><button id="save">Zapisz odczyty JSON</button><p id="status" role="status"></p>'
    return html_page('JARVIS V184 | Przegląd etykiet',body,SCRIPT,dict(ids=ids,hash=digest(encoded(b))))


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('build','page','import'):
        a=sub.add_parser(cmd);a.add_argument('--photo',required=True);a.add_argument('--report',required=True);a.add_argument('--bundle',required=True)
        if cmd=='build':a.add_argument('--limit',type=int,default=24)
        else:a.add_argument('--out',required=True)
        if cmd=='import':a.add_argument('--decision',required=True);a.add_argument('--catalog',required=True)
    a=p.parse_args();blob=read_input(a.photo);r=json.loads(read_input(a.report))
    if a.cmd=='build':b=build(blob,r,a.bundle,a.limit);print(json.dumps(dict(regions=len(b['plan']['selected']),images=len(b['files']))))
    elif a.cmd=='page':write_html(a.out,page(blob,r,a.bundle))
    else:
        result=review(blob,r,a.bundle,json.loads(read_input(a.decision)),Catalog(a.catalog));result['catalog_sha256']=digest(read_input(a.catalog));write_new(a.out,result)
if __name__=='__main__':main()
