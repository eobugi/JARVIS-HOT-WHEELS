"""V37: blind, offline annotation of a verified photo; never shows OCR or suggestions."""
import argparse, base64, html, io, json, os
from pathlib import Path
from PIL import Image, ImageOps
from .workflow import read_input, digest
from .geometry import checked
from .transfer import hash_ok, write_new

KINDS=('development','synthetic','independent_unverified')
SCHEMA='jarvis-blind-reference-v37'

def photo(blob):
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1: raise ValueError('Invalid photo')
        src.load(); im=ImageOps.exif_transpose(src).convert('RGB')
    size=im.size
    im.thumbnail((1800,1800)); f=io.BytesIO(); im.save(f,'PNG')
    return size,'data:image/png;base64,'+base64.b64encode(f.getvalue()).decode('ascii')

def safe_json(data):
    return json.dumps(data,ensure_ascii=True,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')

def html_page(title,body,script,data):
    # No network, external code, or persistent browser storage. Data is inert JSON.
    return ('<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; connect-src \'none\'; base-uri \'none\'; form-action \'none\'">'
            '<title>'+html.escape(title)+'</title><style>body{font:16px system-ui;max-width:1050px;margin:1rem auto;padding:0 12px;color:#17212b;background:#fff}button,input,select{font:inherit;margin:4px;padding:5px}label{display:block}canvas{max-width:100%;touch-action:none;border:1px solid #999}img{max-width:100%}section{border-bottom:1px solid #ccc;padding:12px 0}textarea{width:95%;height:4em}button{cursor:pointer}</style>'
            '<h1>'+html.escape(title)+'</h1>'+body+'<script type="application/json" id="payload">'+safe_json(data)+'</script><script>'+script+'</script></html>')

def write_html(path,content):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as f:f.write(content)

def validate_reference(ref,blob):
    if not isinstance(ref,dict) or set(ref)!={'schema','source_sha256','width','height','kind','region_kind','reviewer_note','complete_review','regions'} or ref['schema']!=SCHEMA or ref['region_kind']!='package_reference' or ref['kind'] not in KINDS or ref['complete_review'] is not True:raise ValueError('Invalid reference or incomplete review')
    if ref['source_sha256']!=digest(blob) or not hash_ok(ref['source_sha256']):raise ValueError('Wrong photo')
    size,_=photo(blob)
    if (ref['width'],ref['height'])!=size or any(type(ref[k]) is not int for k in ('width','height')):raise ValueError('Wrong geometry')
    if not isinstance(ref['reviewer_note'],str) or not 1<=len(ref['reviewer_note'].strip())<=1000:raise ValueError('Missing provenance note')
    for r in checked(ref['regions']):
        if set(r)!={'id','box','expected'} or (r['expected'] is not None and (not isinstance(r['expected'],str) or not 1<=len(r['expected'].strip())<=200)):raise ValueError('Invalid label')
    return ref

SCRIPT=r'''
const d=JSON.parse(document.getElementById('payload').textContent), c=document.getElementById('photo'), ctx=c.getContext('2d'), image=new Image(), rows=[]; let start=null, next=1;
const $=id=>document.getElementById(id);
function draw(){ctx.clearRect(0,0,c.width,c.height);ctx.drawImage(image,0,0,c.width,c.height);ctx.lineWidth=3;ctx.strokeStyle='#ffcc00';ctx.fillStyle='#ffcc00';ctx.font='20px sans-serif';for(const r of rows){let [l,t,b,u]=r.box;ctx.strokeRect(l*c.width,t*c.height,(b-l)*c.width,(u-t)*c.height);ctx.fillText(r.id,l*c.width+4,t*c.height+22);}}
function refresh(){let list=$('rows');list.replaceChildren();for(const r of rows){const line=document.createElement('section'), label=document.createElement('label'), input=document.createElement('input'), remove=document.createElement('button');label.textContent=r.id+' Nazwa (puste = nieznana)';input.value=r.expected||'';input.maxLength=200;input.addEventListener('input',()=>r.expected=input.value.trim()||null);remove.textContent='Usuń';remove.onclick=()=>{rows.splice(rows.indexOf(r),1);refresh()};label.append(input);line.append(label,remove);list.append(line)}draw();}
function pos(e){const b=c.getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),Math.max(0,Math.min(1,(e.clientY-b.top)/b.height))]}
image.onload=()=>{c.width=image.naturalWidth;c.height=image.naturalHeight;draw();$('export').disabled=false};image.src=d.image;
c.onpointerdown=e=>{if(!image.complete||!image.naturalWidth)return;start=pos(e);c.setPointerCapture(e.pointerId)};
c.onpointercancel=()=>{start=null;draw()};c.onpointermove=e=>{if(!start)return;draw();let p=pos(e);ctx.strokeStyle='#00ddff';ctx.strokeRect(start[0]*c.width,start[1]*c.height,(p[0]-start[0])*c.width,(p[1]-start[1])*c.height)};
c.onpointerup=e=>{if(!start)return;let p=pos(e), box=[Math.min(start[0],p[0]),Math.min(start[1],p[1]),Math.max(start[0],p[0]),Math.max(start[1],p[1])];start=null;if(box[2]-box[0]>.002&&box[3]-box[1]>.002&&rows.length<500){rows.push({id:'R'+String(next++).padStart(4,'0'),box,expected:null});refresh()}else draw()};
$('export').onclick=()=>{if(!$('complete').checked||!$('note').value.trim()){ $('status').textContent='Zaznacz pełny przegląd i wpisz pochodzenie danych.';return;}const ref={schema:d.schema,source_sha256:d.source_sha256,width:d.width,height:d.height,kind:$('kind').value,region_kind:'package_reference',reviewer_note:$('note').value.trim(),complete_review:true,regions:rows};const url=URL.createObjectURL(new Blob([JSON.stringify(ref,null,2)],{type:'application/json'})), a=document.createElement('a');a.href=url;a.download='reference-'+d.source_sha256.slice(0,12)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$('status').textContent='Utworzono plik referencji. Sprawdź go przed użyciem.'};
'''

def make_page(blob):
    size,src=photo(blob)
    return html_page('JARVIS V37 | Niezależne oznaczanie','<p>Przeciągnij po obrazie, aby obrysować każde opakowanie. Nie korzystaj z wyników programu. Nazwa nieczytelna pozostaje pusta. Zapis tylko ręczny, lokalny.</p><canvas id="photo"></canvas><div id="rows"></div><label>Pochodzenie <select id="kind"><option value="independent_unverified">Nowe, deklarowane niezależne</option><option value="development">Rozwojowe</option><option value="synthetic">Syntetyczne</option></select></label><label>Notatka o pochodzeniu <input id="note" maxlength="1000"></label><label><input id="complete" type="checkbox"> Sprawdziłem cały obraz, także gdy nie ma opakowań.</label><button id="export" disabled>Pobierz referencję JSON</button><p id="status" role="status"></p>',SCRIPT,dict(schema=SCHEMA,source_sha256=digest(blob),width=size[0],height=size[1],image=src))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('photo');p.add_argument('--out',required=True);a=p.parse_args();write_html(a.out,make_page(read_input(a.photo)))
if __name__=='__main__':main()
