"""Offline manual review of V374 crops; no automatic identity or purchase approval."""
import argparse, base64, copy, html, io, json, re, zipfile
from pathlib import Path
from .workflow import digest, read_input
from .transfer import encoded, write_new
from .recognition_v374 import signature
from . import sold_evidence_v59 as sold, market_data_v364 as vault, fresh_valuation_v319 as fresh, business_flow_v344 as flow
from .collection_operator_v169 import write_html
from .monitor_config_v140 import private_dir
FIELDS=('casting','series','year','code','variant','color','package','condition','evidence')
SCHEMA='jarvis-review-desk-v379'

def desk(report,photos_zip,quantity):
    """V375: bind real photo bytes to label regions; omit scoring/reference answers."""
    from PIL import Image, ImageDraw
    if report.get('schema')!='jarvis-recognition-v374' or type(quantity) is not int or not 1<=quantity<=1000:raise ValueError('Invalid report or quantity')
    rows=report['rows']; hashes={r['source_sha256'] for r in rows}
    if not 1<=len(rows)<=1000 or not 1<=len(hashes)<=8:raise ValueError('Review limits')
    photos={};out=[];seen=set();regions=set()
    with zipfile.ZipFile(photos_zip) as z:
        members=[i for i in z.infolist() if i.filename.startswith('originals/') and not i.is_dir()]
        if len(members)>100 or sum(i.file_size for i in members)>100_000_000:raise ValueError('Photo archive limits')
        for i in members:
            if i.file_size>12_000_000:raise ValueError('Photo limit')
            b=z.read(i);h=digest(b)
            if h in hashes:
                with Image.open(io.BytesIO(b)) as im:
                    if im.width*im.height>25_000_000:raise ValueError('Image limit')
                    photos[h]=im.convert('RGB')
    if set(photos)!=hashes:raise ValueError('Missing original photo')
    for r in rows:
        h=r['source_sha256'];n=r['index'];b=r['crop_box'];im=photos[h];w,hh=im.size
        if type(n) is not int or not 1<=n<=9999 or n in seen or len(b)!=4 or any(type(x) is not int for x in b) or not (0<=b[0]<b[2]<=w and 0<=b[1]<b[3]<=hh) or (h,tuple(b)) in regions:raise ValueError('Invalid or repeated crop')
        seen.add(n);regions.add((h,tuple(b)))
        def jpg(image):
            f=io.BytesIO();image.save(f,'JPEG',quality=82);return base64.b64encode(f.getvalue()).decode('ascii')
        context=im.copy();ImageDraw.Draw(context).rectangle(b,outline='red',width=4);context.thumbnail((1100,1100))
        crop=im.crop(b);crop.thumbnail((1000,500))
        # V376: candidate clues only. No truth labels or default accepted variant.
        opts=[{k:v for k,v in x['reference'].items() if k in ('casting','series','year','code','color','markings','series_no','collector_no','source','note')}|{'conflicts':x['conflicts']} for x in r['variant_options']]
        out.append(dict(id=h[:16]+'-L%04d'%n,photo=h,box=[b[0]/w,b[1]/hh,b[2]/w,b[3]/hh],preferred=r['preferred_review_name'],candidates=r['candidates'],options=opts,blocks=r['blocks'],crop=jpg(crop),context=jpg(context)))
    return dict(schema=SCHEMA,report_sha256=digest(encoded(report)),quantity=quantity,rows=out,physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False)

def apply(d,decision):
    """V377: validate manually entered dispositions; unknowns remain unknown."""
    if d.get('schema')!=SCHEMA or decision.get('schema')!='jarvis-review-decisions-v379' or decision.get('desk_sha256')!=digest(encoded(d)) or decision.get('manual_review') is not True:raise ValueError('Review not bound or not confirmed')
    if set(decision)!={'schema','desk_sha256','manual_review','rows'} or not isinstance(decision['rows'],list):raise ValueError('Decision schema')
    by={r['id']:r for r in d['rows']}; selected={}
    for r in decision['rows']:
        if set(r)!={'id','status','duplicate_of',*FIELDS} or r['id'] not in by or r['id'] in selected or r['status'] not in ('pending','distinct','duplicate','not_car'):raise ValueError('Invalid decision')
        if any(not isinstance(r[k],str) for k in r):raise ValueError('Text required')
        selected[r['id']]=r
    if set(selected)!=set(by):raise ValueError('Each region needs disposition')
    rows=[]
    for id,src in by.items():
        s=selected[id]; fields={k:s[k].strip() for k in FIELDS};status=s['status']
        if status=='distinct' and not all(fields.values()):raise ValueError('Complete variant and manual evidence required')
        if status!='distinct':
            fields={k:fields[k] if k=='evidence' else '' for k in FIELDS}
        name=fields['casting']; rows.append(dict(id=id,photo=src['photo'],box=src['box'],reviewed_name=name,name_decision='manual' if name else 'pending',name_note=fields['evidence'],status=status,duplicate_of=s['duplicate_of'].strip(),**fields))
    # These hashes identify V379 inputs, not native/V17 OCR artifacts.
    lot=dict(schema='jarvis-photo-lot-v18',declared_quantity=d['quantity'],source_evidence=[dict(photo=h,scan_sha256=d['report_sha256'],review_sha256=digest(encoded(d)),manual_sha256=digest(encoded(decision)),native_ocr=False) for h in sorted({r['photo'] for r in rows})],rows=rows)
    sold.validate_lot(lot);return lot

def valuation(d,decision,db,as_of,*,mode):
    """V378: reuse existing exact identity and fresh sale coverage."""
    lot=apply(d,decision);packets,stats=vault.packets_for(db,lot,as_of,mode=mode)
    return dict(lot=lot,coverage=fresh.coverage(lot,packets,as_of),vault=stats,mode=mode,pricing_approved=False)

def panel(d,decision,raw,captured_at,now,source,listing_review,sales_csv,sales_reviewed,single_policy,collection_policy,costs,alarm_policy,*,listing_confirmed=False):
    """V379: import the lot into existing panel using its original binding checks."""
    if listing_confirmed is not True:raise ValueError('Confirm physical correspondence to listing')
    lot=apply(d,decision)
    entries={listing_review['listing_id']:dict(review=listing_review,lot=lot,lot_confirmed=True,sales_csv=sales_csv,sales_reviewed=sales_reviewed)}
    return flow.run(raw,captured_at,now,source,entries,single_policy,collection_policy,costs,alarm_policy)

def render(d):
    e=lambda x:html.escape(str(x),quote=True)
    cards=[]
    for r in d['rows']:
        options=''.join('<li>'+e(' | '.join(str(o.get(k,'')) for k in ('casting','series','year','code','color')))+' | konflikty: '+e(', '.join(o['conflicts']) or 'brak wykrytych')+'</li>' for o in r['options'])
        names=list(dict.fromkeys(([r['preferred']] if r['preferred'] else [])+r['candidates']+[o['casting'] for o in r['options'] if 'casting' in o]))
        list_id='names-'+r['id']
        datalist='<datalist id="'+e(list_id)+'">'+''.join('<option value="'+e(n)+'"></option>' for n in names)+'</datalist>'
        fields=''.join('<label>'+e(label)+'<input name="'+k+'"'+(' list="'+e(list_id)+'"' if k=='casting' else '')+' maxlength="500"></label>' for k,label in [('casting','Model'),('series','Seria'),('year','Rok wydania'),('code','Kod produktu'),('variant','Wariant'),('color','Kolor'),('evidence','Dowód ręcznego sprawdzenia')])
        cards.append('<section data-id="'+e(r['id'])+'"><h2>'+e(r['id'].split('-')[-1])+'</h2><img alt="Wycinek etykiety" src="data:image/jpeg;base64,'+r['crop']+'"><details><summary>Całe zdjęcie z zaznaczeniem</summary><img alt="Oryginalny kontekst" loading="lazy" src="data:image/jpeg;base64,'+r['context']+'"></details><p>Propozycje (niepotwierdzone): '+e(', '.join(r['candidates']) or 'brak')+'</p><ul>'+options+'</ul><p>Blokady: '+e(', '.join(r['blocks']) or 'brak')+'</p><label>Decyzja<select name="status"><option value="pending">Do sprawdzenia</option><option value="distinct">Odrębne auto, wariant sprawdzony</option><option value="duplicate">Duplikat tego samego fizycznego auta</option><option value="not_car">Nie jest autem</option></select></label><div class="fields">'+datalist+fields+'<label>Opakowanie<select name="package"><option value=""></option><option>sealed</option><option>opened</option><option>loose</option><option>damaged</option></select></label><label>Stan<select name="condition"><option value=""></option><option>new</option><option>used</option><option>damaged</option></select></label><label>ID duplikatu (pełne ID)<input name="duplicate_of" maxlength="40"></label></div><small>'+e(r['id'])+'</small></section>')
    script="""document.getElementById('save').addEventListener('click',()=>{if(!document.getElementById('confirm').checked){alert('Potwierdź ręczny przegląd.');return;}const rows=Array.from(document.querySelectorAll('section[data-id]'),s=>Object.assign({id:s.dataset.id},Object.fromEntries(Array.from(s.querySelectorAll('[name]'),x=>[x.name,x.value.trim()]))));const data={schema:'jarvis-review-decisions-v379',desk_sha256:document.body.dataset.hash,manual_review:true,rows};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='review_decisions_v379.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});"""
    return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; object-src \'none\'; base-uri \'none\'; form-action \'none\'"><title>JARVIS V379 | Weryfikacja</title><style>body{font:16px system-ui;max-width:1000px;margin:auto;padding:16px;background:#edf1f5;color:#182536}section{background:white;border:1px solid #d5dce5;border-radius:12px;padding:16px;margin:12px 0}img{max-width:100%;height:auto}label{display:flex;flex-direction:column;gap:4px}input,select,button{font:inherit;padding:9px;min-width:0}.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin:12px 0}button{background:#163b66;color:white;border:0;border-radius:8px;cursor:pointer}small{overflow-wrap:anywhere}</style><body data-hash="'+digest(encoded(d))+'"><h1>JARVIS V379 | Weryfikacja modeli</h1><p>Deklarowana liczba aut: '+str(d['quantity'])+'. Regiony do sprawdzenia: '+str(len(d['rows']))+'. Region nie oznacza odrębnego samochodu. Żadna sugestia nie jest potwierdzona. Sprawdź pełne opakowanie i wariant; jeśli brak dowodu, pozostaw jako do sprawdzenia.</p>'+''.join(cards)+'<label style="display:block"><input id="confirm" type="checkbox"> Potwierdzam ręczne sprawdzenie zaznaczonych decyzji.</label><button id="save" type="button">Zapisz decyzje JSON</button><p>Brak wysyłki, zakupów i automatycznego zatwierdzania. Zapisany plik wymaga walidacji przez JARVIS.</p><script>'+script+'</script></body></html>'

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    b=sub.add_parser('build');b.add_argument('report');b.add_argument('photos');b.add_argument('--quantity',type=int,required=True);b.add_argument('--out',required=True);b.add_argument('--html',required=True)
    a=sub.add_parser('apply');a.add_argument('desk');a.add_argument('decisions');a.add_argument('--out',required=True)
    v=sub.add_parser('valuation');v.add_argument('desk');v.add_argument('decisions');v.add_argument('db');v.add_argument('--as-of',required=True);v.add_argument('--mode',choices=['simulation','reviewed'],required=True);v.add_argument('--out',required=True)
    c=sub.add_parser('panel');c.add_argument('desk');c.add_argument('decisions');c.add_argument('config');c.add_argument('--out',required=True);c.add_argument('--confirm-listing',action='store_true')
    x=p.parse_args(argv);load=lambda p:json.loads(read_input(p))
    if x.cmd=='build':
        private_dir(Path(x.html).parent)
        if Path(x.out).exists() or Path(x.html).exists() or Path(x.out).resolve()==Path(x.html).resolve():raise FileExistsError('New output files required')
        d=desk(load(x.report),x.photos,x.quantity);write_new(x.out,d);write_html(x.html,render(d))
    elif x.cmd=='apply':write_new(x.out,apply(load(x.desk),load(x.decisions)))
    elif x.cmd=='valuation':write_new(x.out,valuation(load(x.desk),load(x.decisions),x.db,x.as_of,mode=x.mode))
    else:
        cfg=load(x.config);raw=read_input(cfg.pop('raw_path'));flow.export(panel(load(x.desk),load(x.decisions),raw,**cfg,listing_confirmed=x.confirm_listing),x.out)
if __name__=='__main__':main()
