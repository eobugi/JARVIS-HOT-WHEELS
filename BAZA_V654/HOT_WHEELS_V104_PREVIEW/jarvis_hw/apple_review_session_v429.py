"""V425-429: resumable offline text review; separate blind reference and scoring."""
import argparse
import json
from pathlib import Path
from . import apple_photo_flow_v424 as flow, apple_auto_review_v419 as review, apple_auto_v414 as auto, apple_panel_v404 as panel, holdout_v48 as holdout
from .evidence import FLAGS, box_valid
from .transfer import write_new, hash_ok
from .collection_operator_v169 import write_html

DRAFT='jarvis-text-review-draft-v429'
FINAL='jarvis-text-review-final-v429'
sha=flow.sha

# V425: bounded, desk-bound editable draft, not an operator attestation.
def initial(d,h):
    review.check(d,h)
    return dict(schema=DRAFT,desk_sha256=h,rows=[dict(id=r['id'],status='pending',name='',note='') for r in d['rows']],missed=[],whole_note='')


def text(v):return isinstance(v,str) and len(v)<=500


def validate_draft(d,h,state):
    review.check(d,h)
    if not isinstance(state,dict) or set(state)!={'schema','desk_sha256','rows','missed','whole_note'} or state['schema']!=DRAFT or state['desk_sha256']!=h or not text(state['whole_note']):raise ValueError('Draft binding or fields')
    rows=state['rows'];missed=state['missed'];ids={r['id'] for r in d['rows']}
    if not isinstance(rows,list) or len(rows)!=len(ids) or not isinstance(missed,list) or len(missed)>150:raise ValueError('Draft limits')
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!={'id','status','name','note'} or not all(text(v) for v in r.values()) or r['id'] not in ids or r['id'] in seen or r['status'] not in review.STATES:raise ValueError('Draft disposition')
        seen.add(r['id'])
    for r in missed:
        if not isinstance(r,dict) or set(r)!={'box','name','note'} or not box_valid(r['box']) or not text(r['name']) or not text(r['note']):raise ValueError('Draft missed label')
    return state

# V426: final audit must pass the unchanged V424/V419 checks.
def finalize(d,h,packet):
    if not isinstance(packet,dict) or set(packet)!={'schema','desk_sha256','draft','manual_review','whole_photo_reviewed'} or packet['schema']!=FINAL or packet['desk_sha256']!=h or packet['manual_review'] is not True or type(packet['whole_photo_reviewed']) is not bool:raise ValueError('Final confirmation or binding')
    s=validate_draft(d,h,packet['draft'])
    dec=dict(schema=review.DECISIONS,desk_sha256=h,manual_review=True,rows=s['rows'])
    supp=dict(schema=flow.SUPPLEMENT,desk_sha256=h,whole_photo_reviewed=packet['whole_photo_reviewed'],note=s['whole_note'],missed=s['missed'])
    a=flow.audit(d,h,dec,supp)
    return dict(schema='jarvis-review-session-audit-v429',desk_sha256=h,final_sha256=sha(packet),audit=a,independence_verified=False,**FLAGS)

PANEL='''<section id="missing-panel"><h2>Pominięte etykiety</h2><p>Zaznacz dwa przeciwległe rogi napisu na zdjęciu lub wpisz współrzędne 0 do 1. Możesz dodać także nieukończoną korektę do szkicu.</p><button id="pick" type="button">Zaznacz na zdjęciu</button><div id="coords"><label>Lewo<input id="left" type="number" min="0" max="1" step="any"></label><label>Góra<input id="top" type="number" min="0" max="1" step="any"></label><label>Prawo<input id="right" type="number" min="0" max="1" step="any"></label><label>Dół<input id="bottom" type="number" min="0" max="1" step="any"></label></div><label>Napis<input id="miss-name" maxlength="500"></label><label>Notatka<input id="miss-note" maxlength="500"></label><button id="add-miss" type="button">Dodaj pominiętą etykietę</button><div id="miss-list"></div></section><section><h2>Zapis i wznowienie</h2><p>Szkic nie potwierdza modeli ani ręcznego przeglądu. Zapisz plik lokalnie; nie jest wysyłany.</p><button id="save-draft" type="button">Zapisz szkic JSON</button><label>Wczytaj szkic tego zdjęcia<input id="load-draft" type="file" accept=".json,application/json"></label><label>Notatka z przeglądu całego zdjęcia<input id="whole-note" maxlength="500"></label><label><input id="whole" type="checkbox" style="display:inline;width:auto"> Potwierdzam przegląd całego zdjęcia (nie liczbę samochodów).</label><p id="status-message" role="status" aria-live="polite"></p></section>'''

# V427: browser-only geometry, draft download/resume, explicit fresh confirmation.
SCRIPT=r'''const byId=id=>document.getElementById(id);
const hash=document.body.dataset.hash;
const fields=['left','top','right','bottom'];
const image=byId('photo').querySelector('img');
let missed=[], selecting=false, first=null;
const msg=t=>{byId('status-message').textContent=t;};
const invalidate=()=>{byId('confirm').checked=false;byId('whole').checked=false;};
const boxOK=b=>Array.isArray(b)&&b.length===4&&b.every(n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=1)&&b[0]<b[2]&&b[1]<b[3];
const textOK=s=>typeof s==='string'&&Array.from(s).length<=500;
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join('|')===k.slice().sort().join('|');
function validate(s){
 if(!keys(s,['schema','desk_sha256','rows','missed','whole_note'])||s.schema!=='jarvis-text-review-draft-v429'||s.desk_sha256!==hash||!textOK(s.whole_note)||!Array.isArray(s.rows)||s.rows.length!==rows().length||!Array.isArray(s.missed)||s.missed.length>150)throw Error('Nieprawidłowy szkic lub inne zdjęcie.');
 const ids=new Set(rows().map(r=>r.dataset.id));
 for(const r of s.rows){if(!keys(r,['id','status','name','note'])||!ids.delete(r.id)||!['pending','label','not_label','unreadable'].includes(r.status)||!textOK(r.name)||!textOK(r.note))throw Error('Nieprawidłowa decyzja w szkicu.');}
 for(const r of s.missed){if(!keys(r,['box','name','note'])||!boxOK(r.box)||!textOK(r.name)||!textOK(r.note))throw Error('Nieprawidłowa pominięta etykieta.');}
 return s;
}
function snapshot(){return validate({schema:'jarvis-text-review-draft-v429',desk_sha256:hash,rows:rows().map(r=>({id:r.dataset.id,status:r.querySelector('[name=status]').value,name:r.querySelector('[name=name]').value,note:r.querySelector('[name=note]').value})),missed:missed.map(r=>({box:r.box.slice(),name:r.name,note:r.note})),whole_note:byId('whole-note').value});}
function download(data,name){const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function redraw(){
 const list=byId('miss-list');list.replaceChildren();for(const el of document.querySelectorAll('.miss-mark'))el.remove();
 missed.forEach((r,i)=>{const div=document.createElement('div');div.style.borderTop='1px solid #d6dde5';const heading=document.createElement('p');heading.textContent='Pominięta '+(i+1)+' | '+r.box.map(x=>x.toFixed(4)).join(', ');div.append(heading);
 for(const [key,label] of [['name','Napis'],['note','Notatka']]){const l=document.createElement('label');l.textContent=label;const input=document.createElement('input');input.maxLength=500;input.value=r[key];input.dataset.missField=key;input.addEventListener('input',()=>{r[key]=input.value;invalidate();});l.append(input);div.append(l);}
 const del=document.createElement('button');del.type='button';del.textContent='Usuń pominiętą etykietę';del.addEventListener('click',()=>{missed.splice(i,1);redraw();invalidate();});div.append(del);list.append(div);
 const mark=document.createElement('span');mark.className='miss-mark';mark.style.cssText='position:absolute;pointer-events:none;border:2px solid #175acd;left:'+r.box[0]*100+'%;top:'+r.box[1]*100+'%;width:'+(r.box[2]-r.box[0])*100+'%;height:'+(r.box[3]-r.box[1])*100+'%';byId('photo').append(mark);});
}
byId('pick').addEventListener('click',()=>{selecting=true;first=null;byId('photo').classList.add('picking');byId('photo').scrollIntoView();msg('Kliknij pierwszy róg, następnie drugi.');});
byId('photo').addEventListener('click',e=>{if(!selecting)return;e.preventDefault();e.stopImmediatePropagation();const b=image.getBoundingClientRect();if(!b.width||!b.height)return;const x=Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),y=Math.max(0,Math.min(1,(e.clientY-b.top)/b.height));if(!first){first=[x,y];return;}const box=[Math.min(first[0],x),Math.min(first[1],y),Math.max(first[0],x),Math.max(first[1],y)];first=null;selecting=false;byId('photo').classList.remove('picking');fields.forEach((k,i)=>byId(k).value=box[i].toFixed(6));byId('missing-panel').scrollIntoView();msg('Uzupełnij napis i dodaj etykietę.');},true);
byId('add-miss').addEventListener('click',()=>{const values=fields.map(k=>byId(k).value);const b=values.map(Number);if(values.some(x=>x==='')||!boxOK(b)||missed.length>=150){msg('Nieprawidłowy prostokąt lub limit etykiet.');return;}missed.push({box:b,name:byId('miss-name').value,note:byId('miss-note').value});fields.forEach(k=>byId(k).value='');byId('miss-name').value='';byId('miss-note').value='';redraw();invalidate();msg('Dodano etykietę do szkicu.');});
for(const r of rows())r.addEventListener('input',invalidate);
for(const b of document.querySelectorAll('button[data-candidate]'))b.addEventListener('click',invalidate);
byId('whole-note').addEventListener('input',invalidate);
function pendingInput(){return fields.some(k=>byId(k).value!=='')||byId('miss-name').value!==''||byId('miss-note').value!==''||selecting;}
byId('save-draft').addEventListener('click',()=>{try{if(pendingInput())throw Error('Dodaj rozpoczętą etykietę przed zapisem.');download(snapshot(),'jarvis_v429_draft.json');msg('Szkic gotowy do pobrania.');}catch(e){msg(e.message);}});
byId('load-draft').addEventListener('change',async()=>{try{const f=byId('load-draft').files[0];if(!f)return;if(f.size>2000000)throw Error('Zbyt duży plik.');const s=validate(JSON.parse(await f.text()));for(const r of rows()){const v=s.rows.find(x=>x.id===r.dataset.id);for(const k of ['status','name','note'])r.querySelector('[name='+k+']').value=v[k];}missed=s.missed;byId('whole-note').value=s.whole_note;fields.forEach(k=>byId(k).value='');byId('miss-name').value='';byId('miss-note').value='';selecting=false;first=null;byId('photo').classList.remove('picking');redraw();invalidate();msg('Szkic wczytany. Potwierdzenia wyzerowane.');}catch(e){msg(e.message);}finally{byId('load-draft').value='';}});
byId('save').addEventListener('click',()=>{try{if(pendingInput())throw Error('Dodaj rozpoczętą etykietę przed zapisem.');if(!byId('confirm').checked)throw Error('Potwierdź ręczny przegląd.');const s=snapshot();for(const r of s.rows){if((r.status==='label'&&(!r.name.trim()||!r.note.trim()))||(r.status!=='label'&&r.name.trim())||(['not_label','unreadable'].includes(r.status)&&!r.note.trim()))throw Error('Uzupełnij decyzję: '+r.id);}for(const r of s.missed)if(!r.name.trim()||!r.note.trim())throw Error('Uzupełnij ręcznie dodaną etykietę.');if(byId('whole').checked&&(!s.whole_note.trim()||s.rows.some(r=>r.status==='pending')))throw Error('Przegląd całego zdjęcia wymaga notatki i braku decyzji oczekujących.');download({schema:'jarvis-text-review-final-v429',desk_sha256:hash,draft:s,manual_review:true,whole_photo_reviewed:byId('whole').checked},'jarvis_v429_final.json');msg('Plik gotowy. Wymaga walidacji JARVIS.');}catch(e){msg(e.message);}});
'''


def render(d,h):
    base=review.render(d,h)
    prefix=review.SCRIPT.split("document.getElementById('save').addEventListener",1)[0]
    if base.count(review.SCRIPT)!=1:raise ValueError('Unexpected base panel')
    return base.replace(review.SCRIPT,prefix+SCRIPT).replace('<label><input id="confirm"',PANEL+'<label><input id="confirm"',1).replace('Zapisz decyzje JSON','Eksportuj do walidacji JARVIS').replace('JARVIS V419','JARVIS V429').replace('</style>','.picking{cursor:crosshair}.picking .mark{pointer-events:none}#coords{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}</style>')


# V428: blind reference UI with no proposal inputs; sealed before evaluation.
def reference_page(root,prepared,ph):
    folder,r,p,m=flow.verify_prepared(root,prepared,ph)
    return holdout.make_page(flow.local_bytes(folder/'source.image'))


def seal_reference(root,prepared,ph,ref):
    folder,r,p,m=flow.verify_prepared(root,prepared,ph)
    receipt=panel.intake(root,p,r['protocol_sha256'],folder/'source.image',ref)
    if receipt['receipt']['photo_sha256']!=r['photo_sha256'] or [ref['width'],ref['height']]!=m['size']:raise ValueError('Reference photo mismatch')
    return dict(schema='jarvis-blind-reference-seal-v429',prepared_sha256=ph,reference_sha256=sha(ref),receipt=receipt,independence_verified=False,**FLAGS)


def evaluate(root,prepared,ph,result,rh,ref,seal,seal_hash):
    if not hash_ok(seal_hash) or sha(seal)!=seal_hash or seal!=seal_reference(root,prepared,ph,ref):raise ValueError('Reference seal mismatch')
    rr,d=flow.verify(root,prepared,ph,result,rh)
    folder,r,p,m=flow.verify_prepared(root,prepared,ph)
    raw=flow.local_json(Path(result)/'raw.json');pred=flow.local_json(Path(result)/'prediction.json')
    score=auto.evaluate(root,p,r['protocol_sha256'],folder/'input',m,r['input_sha256'],raw,pred,rr['prediction_sha256'],folder/'source.image',ref,seal['reference_sha256'])
    return dict(schema='jarvis-blind-score-v429',prepared_sha256=ph,result_sha256=rh,seal_sha256=seal_hash,mode=rr['mode'],score=score,reference_order_attested=False,independence_verified=False,**FLAGS)

# V429: local CLI; never write into protected bundles.
def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);subs=parser.add_subparsers(dest='cmd',required=True)
    for cmd in ('panel','draft-check','finalize','reference-page','seal-reference','evaluate'):
        a=subs.add_parser(cmd);a.add_argument('root');a.add_argument('prepared');a.add_argument('prepared_hash')
        if cmd not in ('reference-page','seal-reference'):a.add_argument('result');a.add_argument('result_hash')
        if cmd in ('draft-check','finalize'):a.add_argument('packet')
        if cmd in ('seal-reference','evaluate'):a.add_argument('reference')
        if cmd=='evaluate':a.add_argument('seal');a.add_argument('seal_hash')
        if cmd!='draft-check':a.add_argument('--out',required=True)
    a=parser.parse_args(argv);args=(a.root,a.prepared,a.prepared_hash);protected=(a.prepared,)+((a.result,) if hasattr(a,'result') else ())
    if a.cmd in ('reference-page','seal-reference'):
        data=reference_page(*args) if a.cmd=='reference-page' else seal_reference(*args,flow.external_json(a.reference))
    elif a.cmd=='evaluate':data=evaluate(*args,a.result,a.result_hash,flow.external_json(a.reference),flow.external_json(a.seal),a.seal_hash)
    else:
        rr,d=flow.verify(*args,a.result,a.result_hash);h=rr['desk_sha256']
        if a.cmd=='panel':data=render(d,h)
        elif a.cmd=='draft-check':
            validate_draft(d,h,flow.external_json(a.packet));print(json.dumps(dict(draft_valid=True,desk_sha256=h,**FLAGS)));return
        else:data=finalize(d,h,flow.external_json(a.packet))
    if isinstance(data,str):
        out=flow.external(a.root,a.out)
        if any(out.resolve().is_relative_to(Path(p).resolve()) for p in protected):raise ValueError('Output must not modify workflow bundles')
        write_html(out,data);print(json.dumps(dict(panel=str(out),**FLAGS)))
    else:
        flow.save_external(a.root,a.out,data,protected);print(json.dumps(dict(sha256=sha(data),**FLAGS)))

if __name__=='__main__':main()
