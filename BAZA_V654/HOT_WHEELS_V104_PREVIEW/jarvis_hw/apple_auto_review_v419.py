"""V415-419: offline review of automatic text regions, not car identity approval."""
import argparse, base64, html, io, json, os, re
from pathlib import Path
from . import apple_auto_v414 as auto, apple_holdout_v409 as old
from .evidence import FLAGS, box_valid
from .workflow import digest, read_input
from .transfer import encoded, write_new, hash_ok
from .monitor_config_v140 import private_dir
from .collection_operator_v169 import write_html

SCHEMA='jarvis-auto-text-review-v419'
DECISIONS='jarvis-auto-text-decisions-v419'
STATES=('pending','label','not_label','unreadable')
sha=old.sha
load=old.load

def jpg(im,limit):
    im=im.copy();im.thumbnail(limit);buf=io.BytesIO();im.save(buf,'JPEG',quality=84)
    return base64.b64encode(buf.getvalue()).decode('ascii')

# V415: bind original photo, exact preparation and raw prediction replay.
def build(root,p,expected,folder,m,mh,raw,pred,ph,photo):
    if sha(pred)!=ph or auto.predict(root,p,expected,folder,m,mh,raw)!=pred:
        raise ValueError('Prediction replay mismatch')
    blob=read_input(photo)
    if digest(blob)!=m['source_sha256']:raise ValueError('Photo hash mismatch')
    im=auto.photo_image(blob,p)
    if list(im.size)!=m['size']:raise ValueError('Photo dimensions mismatch')
    for r in m['reads']:
        buf=io.BytesIO();old.profile_image(im,r['box'],'tile').save(buf,'PNG')
        if digest(buf.getvalue())!=r['image_sha256']:raise ValueError('Image derivation mismatch')
    if len(pred['rows'])>150:raise ValueError('Review limit: 150 regions; split photo manually before new preparation')
    rows=[]
    for r in pred['rows']:
        b=r['box']; crop=im.crop(tuple(old.pixel_box(b,*im.size)))
        rows.append(dict(id=r['id'],box=b,crop=jpg(crop,(1000,500)),candidates=r['candidates'],observations=r['observations'],catalog_supported=r['catalog_supported'],preferred=None,status='pending'))
    d=dict(schema=SCHEMA,photo_sha256=m['source_sha256'],size=m['size'],photo=jpg(im,(1800,1800)),protocol_sha256=expected,input_sha256=mh,prediction_sha256=ph,raw_sha256=sha(raw),rows=rows,excluded_geometry=pred['excluded_geometry'],native_origin_attested=False,physical_detection=False,**FLAGS)
    if len(encoded(d))>25_000_000:raise ValueError('Review data too large; split photo')
    return d

def check(d,expected):
    if d.get('schema')!=SCHEMA or not hash_ok(expected) or sha(d)!=expected or any(d.get(k) is not False for k in (*FLAGS,'native_origin_attested','physical_detection')):raise ValueError('Review hash or flags mismatch')
    if not isinstance(d['rows'],list) or len(d['rows'])>150:raise ValueError('Review limits')
    ids=set()
    for r in d['rows']:
        if not isinstance(r['id'],str) or not re.fullmatch(r'A[0-9]{4}',r['id']) or r['id'] in ids or not box_valid(r['box']) or r['status']!='pending' or r['preferred'] is not None:raise ValueError('Invalid review region')
        ids.add(r['id'])
    return d

# V416-417: photo overlay and inspectable evidence; no prefilled model/decision.
SCRIPT="""'use strict';
const rows=()=>Array.from(document.querySelectorAll('section[data-id]'));
for(const b of document.querySelectorAll('button[data-candidate]')){b.addEventListener('click',()=>{b.closest('section').querySelector('[name=name]').value=b.dataset.candidate;});}
for(const b of document.querySelectorAll('button[data-filter]')){b.addEventListener('click',()=>{for(const r of rows())r.hidden=b.dataset.filter!=='all'&&r.dataset.kind!==b.dataset.filter;});}
for(const a of document.querySelectorAll('a[data-region]')){a.addEventListener('click',()=>{const r=document.getElementById(a.dataset.region);r.hidden=false;});}
document.getElementById('save').addEventListener('click',()=>{
 if(!document.getElementById('confirm').checked){alert('Potwierdź ręczny przegląd.');return;}
 const data={schema:'jarvis-auto-text-decisions-v419',desk_sha256:document.body.dataset.hash,manual_review:true,rows:rows().map(r=>({id:r.dataset.id,status:r.querySelector('[name=status]').value,name:r.querySelector('[name=name]').value.trim(),note:r.querySelector('[name=note]').value.trim()}))};
 for(const r of data.rows){if((r.status==='label'&&(!r.name||!r.note))||(r.status!=='label'&&r.name)||(['not_label','unreadable'].includes(r.status)&&!r.note)){alert('Uzupełnij decyzję: '+r.id);return;}}
 const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='jarvis_v419_decisions.json';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
});"""

def render(d,expected):
    check(d,expected);e=lambda v:html.escape(str(v),quote=True)
    supported=sum(r['catalog_supported'] for r in d['rows']);overlay=[];cards=[]
    for r in d['rows']:
        ident=e(r['id']);l,t,rr,b=r['box'];kind='unknown' if not r['catalog_supported'] else ('conflict' if len(r['candidates'])>1 else 'single')
        style=f'left:{l*100:.6f}%;top:{t*100:.6f}%;width:{(rr-l)*100:.6f}%;height:{(b-t)*100:.6f}%'
        overlay.append(f'<a href="#{ident}" data-region="{ident}" class="mark {kind}" style="{style}" aria-label="Region {ident}"><span>{ident}</span></a>')
        hints=''.join('<li><button type="button" data-candidate="'+e(c['name'])+'">Wpisz: '+e(c['name'])+'</button> | dokładne kafelki: '+e(', '.join(c['exact_tiles']) or 'brak')+' | przybliżone: '+e(', '.join(c['approx_tiles']) or 'brak')+'</li>' for c in r['candidates'])
        evidence=''.join('<li>'+e(o['id'])+' | '+e(o['text'])+' | OCR '+e(o['confidence'])+'</li>' for o in r['observations'])
        heading={'unknown':'Brak propozycji','conflict':'Wiele propozycji','single':'Jedna propozycja (niepotwierdzona)'}[kind]
        cards.append(f'<section id="{ident}" data-id="{ident}" data-kind="{kind}"><h2>{ident} | {heading}</h2><img alt="Wycinek tekstu {ident}" src="data:image/jpeg;base64,{e(r["crop"])}"><ol>{hints}</ol><details><summary>Surowe odczyty</summary><ul>{evidence}</ul></details><label>Decyzja<select name="status"><option value="pending">Do sprawdzenia</option><option value="label">Napis odczytany ręcznie</option><option value="not_label">Inny napis</option><option value="unreadable">Nieczytelny</option></select></label><label>Nazwa odczytana z etykiety<input name="name" maxlength="500"></label><label>Uzasadnienie ręczne<input name="note" maxlength="500"></label><a href="#photo">Wróć do zdjęcia</a></section>')
    excluded=''.join('<li>'+e(o['id'])+' | '+e(o['text'])+' | '+e(o['geometry'])+'</li>' for o in d['excluded_geometry'])
    return '''<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'"><title>JARVIS V419 | Automatyczny OCR</title><style>
*{box-sizing:border-box}body{font:16px system-ui,sans-serif;max-width:1180px;margin:auto;padding:20px;background:#f3f5f8;color:#182336}h1{font-size:26px}h2{font-size:18px}section{background:white;border:1px solid #d6dde5;border-radius:12px;padding:18px;margin:14px 0;scroll-margin:20px}section:target{outline:3px solid #2563eb}img{max-width:100%;height:auto}button,select,input{font:inherit;padding:9px;margin:4px 0;border:1px solid #8693a4;border-radius:7px;background:white;color:#182336}button{cursor:pointer}label{display:block;margin:10px 0}label input,label select{display:block;width:100%}.photo{position:relative;display:inline-block;max-width:100%;line-height:0}.photo img{display:block;width:100%}.mark{position:absolute;border:2px solid #087443;min-width:2px;min-height:2px}.mark.conflict{border-color:#b65b00}.mark.unknown{border-color:#b52f34;border-style:dashed}.mark span{position:absolute;top:0;left:0;background:#182336;color:white;padding:2px 4px;font-size:10px;line-height:1.1;transform:translateY(-100%)}.mark:focus{outline:3px solid #2563eb;z-index:5}#save{background:#163b75;color:white;padding:12px 20px}li{margin:5px 0}.notice{background:#fff7e6;padding:12px;border:1px solid #d5b66b;border-radius:8px}a{color:#174c95}[hidden]{display:none!important}
</style></head><body data-hash="'''+e(expected)+'''"><h1>JARVIS V419 | Przegląd etykiet</h1><p class="notice">Tryb offline. Prostokąty oznaczają tekst, nie fizyczne samochody. Nie zatwierdzają wariantu, liczby aut, wyceny ani zakupu. Odczyty z kafelków mogą być skorelowane.</p><p>Regiony tekstu: '''+str(len(d['rows']))+' | z propozycjami: '+str(supported)+' | bez propozycji: '+str(len(d['rows'])-supported)+'''</p><p>Zielony: jedna sugestia; pomarańczowy: wiele; czerwony: brak. Kliknij obszar, aby przejść do korekty.</p><div id="photo" class="photo"><img alt="Zdjęcie źródłowe" src="data:image/jpeg;base64,'''+e(d['photo'])+'">'+''.join(overlay)+'''</div><p><button data-filter="all">Wszystkie</button> <button data-filter="conflict">Wiele propozycji</button> <button data-filter="unknown">Bez propozycji</button> <button data-filter="single">Jedna propozycja</button></p>'''+(''.join(cards) or '<p>Brak wykrytych regionów. Nie oznacza braku samochodów.</p>')+'<details><summary>Odczyty odrzucone przez geometrię ('+str(len(d['excluded_geometry']))+')</summary><ul>'+excluded+'''</ul></details><label><input id="confirm" type="checkbox" style="display:inline;width:auto"> Potwierdzam ręczny przegląd wpisanych decyzji, także pozostawionych jako oczekujące.</label><button id="save" type="button">Zapisz decyzje JSON</button><script>'''+SCRIPT+'</script></body></html>'

# V418: validate every disposition and bind to the exact desk. Text review only.
def apply(d,expected,decision):
    check(d,expected)
    if not isinstance(decision,dict) or set(decision)!={'schema','desk_sha256','manual_review','rows'} or decision['schema']!=DECISIONS or decision['desk_sha256']!=expected or decision['manual_review'] is not True or not isinstance(decision['rows'],list):raise ValueError('Manual review not bound or confirmed')
    by={r['id']:r for r in d['rows']};seen={}
    for r in decision['rows']:
        if not isinstance(r,dict) or set(r)!={'id','status','name','note'} or any(not isinstance(v,str) or len(v)>500 for v in r.values()) or r['id'] not in by or r['id'] in seen or r['status'] not in STATES:raise ValueError('Invalid disposition')
        name,note=r['name'].strip(),r['note'].strip();status=r['status']
        if (status=='label' and (not name or not note)) or (status!='label' and name) or (status in ('not_label','unreadable') and not note):raise ValueError('Incomplete manual evidence')
        src=by[r['id']];seen[r['id']]=dict(id=r['id'],box=src['box'],status=status,manual_name=name,manual_note=note,listed_candidate=name in [c['name'] for c in src['candidates']] if name else None)
    if set(seen)!=set(by):raise ValueError('Each region needs disposition')
    return dict(schema='jarvis-auto-text-reviewed-v419',desk_sha256=expected,decision_sha256=sha(decision),photo_sha256=d['photo_sha256'],prediction_sha256=d['prediction_sha256'],rows=[seen[k] for k in by],physical_detection=False,complete_photo_review_attested=False,native_origin_attested=False,**FLAGS)

# V419: private local package with completion marker; no overwrites.
def export(d,out):
    expected=sha(d);page=render(d,expected);out=Path(out);private_dir(out.parent);out.mkdir(mode=0o700)
    write_new(out/'desk.json',d);write_html(out/'review.html',page)
    receipt=dict(schema='jarvis-auto-review-bundle-v419',desk_sha256=expected,files={n:digest(read_input(out/n)) for n in ('desk.json','review.html')},**FLAGS)
    write_new(out/'complete.json',receipt);return receipt

def verify(folder,expected):
    folder=private_dir(folder)
    if {x.name for x in folder.iterdir()}!={'desk.json','review.html','complete.json'}:raise ValueError('Incomplete or unexpected review bundle')
    r=load(folder/'complete.json');d=load(folder/'desk.json');check(d,expected)
    if r!=dict(schema='jarvis-auto-review-bundle-v419',desk_sha256=expected,files={n:digest(read_input(folder/n)) for n in ('desk.json','review.html')},**FLAGS) or read_input(folder/'review.html')!=render(d,expected).encode():raise ValueError('Review bundle mismatch')
    return d

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    b=s.add_parser('build')
    for n in ('root','protocol','expected','photo','folder','manifest_hash','raw','prediction','prediction_hash'):b.add_argument(n)
    b.add_argument('--out',required=True)
    v=s.add_parser('verify');v.add_argument('folder');v.add_argument('expected')
    a=s.add_parser('apply');a.add_argument('folder');a.add_argument('expected');a.add_argument('decisions');a.add_argument('--out',required=True)
    x=p.parse_args(argv)
    if x.cmd=='build':
        d=build(x.root,load(x.protocol),x.expected,x.folder,load(Path(x.folder)/'input.json'),x.manifest_hash,load(x.raw),load(x.prediction),x.prediction_hash,x.photo);print(export(d,x.out)['desk_sha256'])
    elif x.cmd=='verify':verify(x.folder,x.expected);print('REVIEW OK')
    else:
        private_dir(Path(x.out).parent);write_new(x.out,apply(verify(x.folder,x.expected),x.expected,load(x.decisions)));print('TEXT REVIEW SAVED; NO PRICE OR VARIANT APPROVAL')
if __name__=='__main__':main()
