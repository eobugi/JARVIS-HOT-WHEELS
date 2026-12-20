"""V40: offline human review screen exporting the V36 decision schema, no auto approval."""
import argparse, csv, io, json, html, base64
from pathlib import Path
from PIL import Image,ImageOps
from . import bridge
from .annotation import html_page,write_html
from .workflow import read_saved,read_input,digest

KEYS=('source_sha256','scan_sha256','report_sha256','review_sha256','manual_sha256')
SCRIPT=r'''
const d=JSON.parse(document.getElementById('payload').textContent), $=x=>document.getElementById(x), editable=[];
function make(tag,txt){let e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;return e;}
for(const r of d.rows){const box=make('section'), image=make('img'), heading=make('h2',r.id);image.src=r.image;image.alt='Wycinek oryginalnego zdjęcia';box.append(heading,image,make('p','Stara sugestia: '+r.legacy_name),make('p','Nowi kandydaci: '+(r.suggestions.join(' | ')||'brak / niejednoznaczność')));if(r.old_decision!=='pending'){box.append(make('p','Zablokowane: '+r.old_decision+' '+r.old_name));$('rows').append(box);continue}
const sel=make('select'),name=make('input'),note=make('input');for(const [v,t] of [['pending','Odłóż'],['accept','Potwierdź starą nazwę'],['correct','Wpisz poprawną nazwę'],['reject','Odrzuć nazwę']]){let o=make('option',t);o.value=v;sel.append(o)};sel.setAttribute('aria-label','Decyzja '+r.id);name.setAttribute('aria-label','Nazwa '+r.id);note.setAttribute('aria-label','Notatka '+r.id);name.maxLength=200;note.maxLength=500;name.disabled=true;note.disabled=true;sel.onchange=()=>{name.value=sel.value==='accept'?r.legacy_name:'';name.disabled=sel.value!=='correct';note.disabled=sel.value==='pending'};for(const [label,control] of [['Decyzja',sel],['Nazwa',name],['Dowód / notatka',note]]){let l=make('label',label+' ');l.append(control);box.append(l)};editable.push({r,sel,name,note});$('rows').append(box)}
$('export').onclick=()=>{if(!$('checked').checked){$('status').textContent='Najpierw potwierdź ręczny przegląd.';return}const decisions=[];for(const x of editable){const decision=x.sel.value;if(decision==='pending')continue;const name=decision==='reject'?'':x.name.value.trim(),note=x.note.value.trim();if((decision!=='reject'&&!name)||!note){$('status').textContent='Brak nazwy lub notatki: '+x.r.id;return}decisions.push({id:x.r.id,decision,name,note})}if(!decisions.length){$('status').textContent='Brak nowych decyzji.';return}const data={...d.hashes,decisions};const u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'})),a=make('a');a.href=u;a.download='decisions-'+d.hashes.source_sha256.slice(0,12)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);$('status').textContent='Zapisano plik do ręcznego importu V36.'};
'''

def build(saved,replay):
    scan,blob,_,hashes,_=read_saved(saved); plan=bridge.prepare(saved,replay)
    oldbytes=read_input(Path(saved)/'review.csv')
    if digest(oldbytes)!=plan['review_sha256'] or hashes['scan.json']!=plan['scan_sha256']:raise ValueError('Review changed during preparation')
    rd=csv.DictReader(io.StringIO(oldbytes.decode('utf-8-sig')),delimiter=';')
    if rd.fieldnames!=bridge.HEADER:raise ValueError('Invalid review header')
    old={}
    for r in rd:
        if set(r)!=set(bridge.HEADER) or any(v is None for v in r.values()) or r['id'] in old or r['decision'] not in ('pending','accept','correct','reject'):raise ValueError('Invalid existing decision')
        old[r['id']]=r
    labels={x['id']:x for x in scan['labels']}
    if set(old)!=set(labels):raise ValueError('Review IDs differ')
    with Image.open(io.BytesIO(blob)) as src:im=ImageOps.exif_transpose(src).convert('RGB')
    rows=[]
    for r in plan['rows']:
        ident=r['legacy_id']; l,t,rr,b=labels[ident]['box'];w,h=im.size
        # Provide context around a text label, not evidence that the whole car was detected.
        crop=im.crop((max(0,int((l-.06)*w)),max(0,int((t-.12)*h)),min(w,int((rr+.06)*w)+1),min(h,int((b+.12)*h)+1)));crop.thumbnail((600,400));f=io.BytesIO();crop.save(f,'JPEG',quality=90)
        rows.append(dict(id=ident,legacy_name=r['legacy_name'],suggestions=r['suggestions'],old_decision=old[ident]['decision'],old_name=old[ident]['name'],image='data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()))
    return html_page('JARVIS V40 | Ręczny przegląd nazw','<p>Sprawdź oryginalne zdjęcie w pełnej rozdzielczości osobno. Wycinki służą orientacji. Nowy kandydat nigdy nie jest automatycznie zatwierdzany. Istniejące decyzje są zablokowane. Wariant, stan i cena pozostają niezatwierdzone.</p><div id="rows"></div><label><input id="checked" type="checkbox"> Osobiście sprawdziłem zdjęcie i wszystkie wybrane decyzje.</label><button id="export">Pobierz decyzje JSON</button><p id="status" role="status"></p>',SCRIPT,dict(hashes={k:plan[k] for k in KEYS},rows=rows))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('saved');p.add_argument('replay');p.add_argument('--out',required=True);a=p.parse_args();write_html(a.out,build(a.saved,a.replay))
if __name__=='__main__':main()
