"""CZ9: native Apple-only diagnostic scan and recovery of unused OCR labels.
No Tesseract, network, reference-bank ranking, automatic acceptance or accuracy claims.
Run with the existing isolated Python: python -I -B script --pilot ... --patches ...
 --preflight ... --photo NEW_PHOTO or --recover-session SESSION --expected-photo-sha256 HASH.
Keep this script outside the isolated pilot; no changes to R1-R7.
"""
import argparse
import base64
import hashlib
import html
import io
import json
import os
from pathlib import Path
import platform
import runpy
import sys
import tempfile
import unittest

R8_SHA = '76d9247a1f86c38db09c502b5e2c41a965309284579a5fbb0c9bf19a8d6778fc'
APP = 'HOT_WHEELS_V104_PREVIEW'
FLAGS = dict(physical_count_confirmed=False, variant_confirmed=False, pricing_approved=False)

def runtime_guard():
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise ValueError('Wymagany rzeczywisty macOS Apple Silicon; brak fallbacku.')
    if sys.prefix == sys.base_prefix or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise ValueError('Użyj istniejącego venv i opcji Python -I -B.')

def preflight(pilot, patches, script):
    if script.is_symlink() or hashlib.sha256(script.read_bytes()).hexdigest() != R8_SHA:
        raise ValueError('Niezgodny skrypt R8.')
    inspect = runpy.run_path(str(script))['inspect']
    state = inspect(pilot, patches)
    if not state['all_applied']:
        raise ValueError('Wymagany kompletny pilot R7.')
    return inspect, state

def numeric_gap_index(catalog, tokenize):
    """Index all catalogue scopes, never hide an excluded competing name."""
    index = {}
    for item in catalog.names.values():
        for name in {r['name'] for r in item['eligible']+item['excluded']}:
            t=tuple(tokenize(name))
            if not 4 <= len(t) <= 10 or not t[0].isalpha() or len(t[0])<3:
                continue
            for i in range(1,len(t)-2):
                if not (t[i].isascii() and t[i].isdigit() and 2<=len(t[i])<=4):
                    continue
                suffix=t[i+1:]
                if len(suffix)<2 or not all(x.isalpha() for x in suffix) or not any(len(x)>=4 for x in suffix):
                    continue
                # A year is not a missing model-number token.
                if len(t[i])==4 and t[i][:2] in ('19','20'):
                    continue
                k=(t[:i],len(t[i]),suffix)
                index.setdefault(k,{})[name]=dict(name=name,number=t[i],
                        scope_ok=bool(item['eligible']) and not item['excluded'])
    return index

def same_line(a,b):
    # Different OCR crops of the same pixels are correlated. Require physical
    # overlap of the shorter fragment and similar row, not independent votes.
    x,y=a['box'],b['box']
    ix=max(0,min(x[2],y[2])-max(x[0],y[0]))
    iy=max(0,min(x[3],y[3])-max(x[1],y[1]))
    minw=min(x[2]-x[0],y[2]-y[0]);minh=min(x[3]-x[1],y[3]-y[1])
    return minw>0 and minh>0 and ix/minw>=.65 and iy/minh>=.65

def gap_hint(observations,index,tokenize):
    """Propose one review-only model when one numeric token looks like letters.
    The rest of the line must match exactly, with a second overlapping partial
    read of the distinctive suffix. Never repair explicitly disagreed digits.
    """
    eligible=[(o,tuple(tokenize(o['text']))) for o in observations
              if o['confidence']>=.75 and len(o['text'])<=1000]
    matches={}
    for o,t in eligible:
        if not 4<=len(t)<=10: continue
        for i in range(1,len(t)-2):
            token=t[i]
            if not (token.isascii() and token.isalpha() and 2<=len(token)<=4):continue
            k=(t[:i],len(token),t[i+1:])
            rows=index.get(k,{})
            if not rows:continue
            # A different catalogue name, even if excluded, is ambiguity.
            if len(rows)!=1:return None
            row=next(iter(rows.values()))
            if not row['scope_ok']:return None
            # Explicit conflicting digits anywhere on this card block a hint.
            if any(len(z)==len(t) and z[:i]==t[:i] and z[i+1:]==t[i+1:]
                   and any(ch.isdigit() for ch in z[i]) and z[i]!=row['number']
                   for _,z in eligible):
                return None
            supporting=[q for q,z in eligible
                        if q['id']!=o['id'] and q['tile']!=o['tile']
                        and z!=t and len(t[i+1:])<=len(z)<len(t)
                        and z[-len(t[i+1:]):]==t[i+1:]
                        and not any(ch.isdigit() for w in z[:-len(t[i+1:])] for ch in w)
                        and same_line(o,q)]
            if supporting:
                q=supporting[0]
                matches[row['name']]=dict(name=row['name'],unread_number=row['number'],
                    primary_text=o['text'],support_text=q['text'],primary_id=o['id'],
                    support_id=q['id'],confirmed=False,independent_reads=False)
    return next(iter(matches.values())) if len(matches)==1 else None

def numeric_gap_hints(assignment,retry_report,catalog,tokenize):
    index=numeric_gap_index(catalog,tokenize)
    hints={}
    by_id={r['index']:r for r in retry_report['rows']}
    for c in assignment['cards']:
        t=by_id[c['index']]
        # Never change an existing OCR candidate, unresolved or otherwise.
        if c['name_review']['candidates'] or t['candidates'] or t['preferred_review_name']:
            continue
        hint=gap_hint(c['observations']+t['observations'],index,tokenize)
        if hint:hints[c['index']]=hint
    return hints

def label_box(box,size):
    from math import floor,ceil,isfinite
    w,h=size
    if len(box)!=4 or not all(isfinite(x) and 0<=x<=1 for x in box) or not box[0]<box[2] or not box[1]<box[3]:
        raise ValueError('Niezgodne współrzędne etykiety.')
    return [floor(box[0]*w),floor(box[1]*h),ceil(box[2]*w),ceil(box[3]*h)]


def edge_profiles(im):
    """Bounded, colour-independent gradients; no packaging colour assumptions."""
    import numpy as np
    sample=im.copy()
    sample.thumbnail((1600,1600))
    a=np.asarray(sample.convert('RGB'),dtype=np.int16)
    dx=np.max(np.abs(np.diff(a,axis=1,prepend=a[:,:1,:])),axis=2)
    dy=np.max(np.abs(np.diff(a,axis=0,prepend=a[:1,:,:])),axis=2)
    return dx,dy


def edge_context(box,profiles,size,other_boxes):
    """Optional edge-supported context strip, expressly NOT a physical card box."""
    import numpy as np
    dx,dy=profiles; h,w=dx.shape
    x0,y0,x1,y1=label_box(box,(w,h))
    lw=x1-x0; lh=y1-y0
    if lw<12 or lh<3:return None
    # Search for persistent vertical boundaries above the label, and bottom nearby.
    # No forced grid, no fixed number of columns, no inference when edges are weak.
    band_top=max(0,y0-min(round(.8*lw),round(.23*h)))
    if y0-band_top<max(12,2*lh):return None
    band=dx[band_top:y0]
    # Permit slight perspective drift: count edge support in a +/- 2 px window.
    padded=np.pad(band,((0,0),(2,2)),mode='edge')
    score=np.mean(np.maximum.reduce([padded[:,i:i+w] for i in range(5)])>=32,axis=0)
    margin=max(4,round(.08*lw))
    reach=min(round(1.7*lw),round(.24*w))
    def choose(values,start,end,threshold=.55):
        start=max(2,start);end=min(len(values)-2,end)
        if end<=start:return None
        section=values[start:end]; k=int(np.argmax(section))+start
        if values[k]<threshold:return None
        # Reject comparable separated peaks rather than choose by arbitrary tie.
        alt=np.r_[values[start:max(start,k-8)],values[min(end,k+9):end]]
        if len(alt) and float(np.max(alt))>=float(values[k])-.06:return None
        return k
    left=choose(score,x0-reach,x0-margin)
    right=choose(score,x1+margin,x1+reach)
    if left is None or right is None or not 1.15*lw<=right-left<=4.2*lw:return None
    horizontal=dy[:,left:right]
    padded=np.pad(horizontal,((2,2),(0,0)),mode='edge')
    across=np.mean(np.maximum.reduce([padded[i:i+h] for i in range(5)])>=32,axis=1)
    bottom=choose(across,y1+1,y1+max(8,3*lh),.45)
    if bottom is None:return None
    candidate=[left/w,band_top/h,right/w,bottom/h]
    # Don't join two distinct label regions into one apparent package.
    for q in other_boxes:
        ix=max(0,min(candidate[2],q[2])-max(candidate[0],q[0]))
        iy=max(0,min(candidate[3],q[3])-max(candidate[1],q[1]))
        if ix*iy>=.5*(q[2]-q[0])*(q[3]-q[1]):return None
    return label_box(candidate,size)


def split_label_rows(index,obs,tokenize=None):
    """Only join adjacent lines in the SAME tile with an exact multiword catalogue name."""
    if index is None:return []
    from collections import defaultdict
    if tokenize is None:
        from jarvis_hw.rank import identity_tokens as tokenize
    tiles=defaultdict(list)
    for o in obs:
        if o['confidence']>=.5 and o['reason']=='outside':
            tiles[o['tile']].append(o)
    pairs=[]
    for tile,lines in tiles.items():
        lines.sort(key=lambda o:(o['box'][1],o['box'][0],o['id']))
        for i,a in enumerate(lines):
            if not 2<=len(tokenize(a['text']))<=10:continue
            x=a['box'];h=x[3]-x[1]
            for b in lines[i+1:]:
                y=b['box'];hh=y[3]-y[1]
                if y[1]-x[3]>2*h:break
                if not 1<=len(tokenize(b['text']))<=3:continue
                gap=y[1]-x[3]
                if not -.2*min(h,hh)<=gap<=.8*max(h,hh) or not .55<=hh/h<=1.8:continue
                overlap=max(0,min(x[2],y[2])-max(x[0],y[0]))
                if overlap<.65*min(x[2]-x[0],y[2]-y[0]):continue
                if abs((x[0]+x[2]-y[0]-y[2])/2)>.35*max(x[2]-x[0],y[2]-y[0]):continue
                tokens=tuple(tokenize(a['text']+' '+b['text']))
                # Strict literal lookup only; no fuzzy cross-line concatenations.
                hit=index.exact.get(tokens,{})
                if not hit:continue
                box=[min(x[0],y[0]),min(x[1],y[1]),max(x[2],y[2]),max(x[3],y[3])]
                candidates=[dict(e,exact_tiles=[tile],approx_tiles=[],evidence=[
                    dict(observation=a['id'],kind='literal_split',tile=tile),
                    dict(observation=b['id'],kind='literal_split',tile=tile)]) for e in hit.values()]
                # Identical candidate names in separate positions stay separate.
                if any(set(hit)=={c['name'] for c in r['candidates']}
                       and same_line(dict(box=box),r)
                       for r in pairs):continue
                pairs.append(dict(id=f'S{len(pairs)+1:04d}',box=box,
                                  observations=[a,b],candidates=candidates,split=True))
    return pairs


def recover_labels(im,assignment,index,proposals):
    """Recover catalog-backed unassigned observations without promoting any identity."""
    obs=assignment['unassigned']
    if len({o['id'] for o in obs})!=len(obs):raise ValueError('Powtórzone ID OCR.')
    if any(o['reason'] not in ('outside','ambiguous') for o in obs):
        raise ValueError('Niezgodny powód nieprzypisania OCR.')
    # The existing matcher keeps all catalog scopes and groups spatially, not by name.
    rows=proposals(index,obs)
    if sorted(o['id'] for r in rows for o in r['observations'])!=sorted(o['id'] for o in obs):
        raise ValueError('Niezgodne rozliczenie odczytów.')
    result=[]
    # A single word such as 'ROADSTER' is insufficient to identify an unassigned label.
    supported=[dict(r,candidates=[c for c in r['candidates'] if len(c['name'].split())>=2])
               for r in rows]
    supported=[r for r in supported if r['candidates']]+split_label_rows(index,obs)
    profiles=edge_profiles(im) if supported else None
    for r in supported:
        box=r['box']
        # A partial representative can coexist with a wider repeated read; show union.
        boxes=[o['box'] for o in r['observations']]
        box=[min(b[0] for b in boxes),min(b[1] for b in boxes),
             max(b[2] for b in boxes),max(b[3] for b in boxes)]
        pixel=label_box(box,im.size)
        reasons=sorted({o['reason'] for o in r['observations']})
        context=edge_context(box,profiles,im.size,[q['box'] for q in supported if q is not r]) if reasons==['outside'] else None
        result.append(dict(id=r['id'],box=box,pixel_box=pixel,
            edge_context_box=context,observations=r['observations'],candidates=r['candidates'],
            reasons=reasons,preferred_review_name=None,confirmed=False,
            physical_geometry_verified=False,independent_reads=False))
    return result


def image_tag(im, alt, limit):
    im = im.copy()
    im.thumbnail(limit)
    f = io.BytesIO()
    im.convert('RGB').save(f, 'JPEG', quality=83)
    return '<img alt="' + html.escape(alt, quote=True) + '" src="data:image/jpeg;base64,' + base64.b64encode(f.getvalue()).decode('ascii') + '">'

def render(im, assignment, retry_report, *, historical=False, hints=None, recovered=None, reused=False):
    """Render already verified data. Never performs or claims a fresh OCR scan."""
    from PIL import ImageDraw
    e = lambda value: html.escape(str(value), quote=True)
    hints = hints or {}
    by_id = {r['index']:r for r in retry_report['rows']}
    if len(by_id) != len(retry_report['rows']) or set(by_id) != {c['index'] for c in assignment['cards']}:
        raise ValueError('Niezgodne karty R1.')
    def items(names):
        return '<ul>' + ''.join('<li>'+e(n)+'</li>' for n in names) + '</ul>' if names else '<p>Brak sugestii</p>'
    overview = im.copy()
    draw = ImageDraw.Draw(overview)
    width = max(2, max(im.size)//350)
    parts = []
    for c in assignment['cards']:
        i = c['index']
        t = by_id[i]
        l, top, r, b = c['pixel_box']
        draw.rectangle((l,top,r-1,b-1), outline='#ffda32', width=width)
        draw.text((l+width,top+width), str(i), fill='#ffda32', stroke_width=2, stroke_fill='#171717')
        baseline = c['name_review']['preferred_review_name']
        final = t['preferred_review_name']
        status = ('Nowa sugestia OCR' if not baseline and final else
                  'Sugestia OCR do ręcznej kontroli' if final else 'Nierozstrzygnięte')
        reads = list(dict.fromkeys(o['text'] for o in c['observations']))
        retry_reads = list(dict.fromkeys(o['text'] for o in t['observations']))
        hint=hints.get(i)
        extra=('<h3>Dodatkowa sugestia katalogowa (niepotwierdzona)</h3><p><strong>'+
               e(hint['name'])+'</strong></p><p>Nieczytelny numer: '+e(hint['unread_number'])+
               ' odtworzony z katalogu, nie odczytany ze zdjęcia.</p><p>Odczyty: '+
               e(hint['primary_text'])+' | '+e(hint['support_text'])+'</p>') if hint else ''
        parts.append('<article><h2>Obszar '+e(i)+'</h2>'+image_tag(im.crop((l,top,r,b)),f'Obszar {i}',(600,400))+
                     '<p><strong>'+e(status)+'</strong></p><p>Pierwszy odczyt: '+e(baseline or 'brak jednoznacznej sugestii')+
                     '</p><p>Po ponownym OCR: '+e(final or 'brak jednoznacznej sugestii')+
                     '</p><h3>Kandydaci katalogowi</h3>'+items(t['candidates'])+extra+
                     '<details><summary>Odczytane napisy</summary><h3>Apple Vision, pierwszy odczyt</h3>'+items(reads)+
                     '<h3>Ponowny OCR</h3>'+items(retry_reads)+'</details></article>')
    recovered=recovered or []
    labels=[]
    for row in recovered:
        l,t,r,b=row['pixel_box']
        draw.rectangle((l,t,r-1,b-1),outline='#19e0ff',width=width)
        draw.text((l,max(0,t-width*6)),row['id'],fill='#19e0ff',stroke_width=2,stroke_fill='#171717')
        context=row['edge_context_box']
        if context:
            draw.rectangle(tuple(context),outline='#ffffff',width=width)
        hits=[]
        for c in row['candidates']:
            kind=('dosłowny odczyt z dwóch sąsiednich wierszy' if row['id'].startswith('S') else
                  'dosłowny odczyt / alias rocznika' if c['exact_tiles'] else 'słaba sugestia po korekcie tekstu')
            scope=('zakres mieszany' if c['eligible'] and c['excluded'] else
                   'poza zakresem katalogu' if c['excluded'] or not c['eligible'] else 'w zakresie katalogu')
            hits.append(c['name']+' | '+kind+' | '+scope)
        pad=max(3,(b-t)//2)
        crop=context or [max(0,l-pad),max(0,t-pad),min(im.width,r+pad),min(im.height,b+pad)]
        labels.append('<article><h2>Etykieta '+e(row['id'])+'</h2>'+
                      image_tag(im.crop(tuple(crop)),'Fragment z odczytem',(600,400))+
                      '<p>'+('Kontekst krawędziowy, nie obrys opakowania.' if context else 'Fragment napisu, nie obrys opakowania.')+
                      ' Przyczyna: '+e(', '.join(row['reasons']))+'</p><h3>Kandydaci katalogowi, bez potwierdzenia</h3>'+
                      items(hits)+'<details><summary>Oryginalne odczyty</summary>'+
                      items(list(dict.fromkeys(o['text'] for o in row['observations'])))+'</details></article>')
    mode = ('Odtworzenie historyczne, wyłącznie test panelu' if historical else
            'Odzysk odczytów z poprzedniej sesji Apple Vision, bez nowego OCR' if reused else 'Próba Apple Vision na nowym zdjęciu')
    return """<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>Hot Wheels | Pierwsze rozpoznawanie</title><style>
body{font:16px system-ui;max-width:1100px;margin:auto;padding:20px;background:#f4f4f2;color:#151719}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}
article{background:white;border:1px solid #dededb;padding:16px;border-radius:12px;overflow-wrap:anywhere}
img{display:block;width:auto;max-width:100%;height:auto;border-radius:6px}h2,h3{margin:.5em 0}summary{cursor:pointer}
</style></head><body><h1>Hot Wheels | Pierwsze rozpoznawanie</h1><p>""" + e(mode) + '</p><p>Wykryte obszary: '+e(len(parts)) + ' · nie jest to potwierdzona liczba samochodów.</p><p>Sprawdź też pominięte auta na całym zdjęciu. Sugestie OCR nie potwierdzają modelu ani wariantu. Ranking wizualny na banku referencji nie był uruchamiany; brak pomiaru trafności.</p>'+image_tag(overview,'Całe zdjęcie z zaznaczoną geometrią',(1300,1000))+'<main>'+''.join(parts)+'</main><h2>Odzyskane etykiety OCR: '+e(len(labels))+'</h2><p>Błękitne ramki oznaczają napisy, białe opcjonalny kontekst krawędziowy. Kilka etykiet może dotyczyć tego samego opakowania. Nie są licznikiem samochodów, a oznaczenia w zestawach mogą dotyczyć różnych pojazdów.</p><main>'+''.join(labels)+'</main><p>Nieprzypisane odczyty: '+e(len(assignment['unassigned']))+' (pierwszy OCR), '+e(len(retry_report['unassigned']))+' (ponowny OCR).</p><details><summary>Wszystkie nieprzypisane napisy</summary>'+items(list(dict.fromkeys(o['text'] for o in assignment['unassigned'])))+'</details></body></html>'

def scan(pilot, patches, script, photo):
    runtime_guard()
    inspect, initial = preflight(pilot, patches, script)
    if photo.is_symlink() or not photo.is_file():
        raise ValueError('Wymagane zwykłe zdjęcie, bez symlinku.')
    sys.path.insert(0,str(pilot/APP))
    from jarvis_hw import apple_photo_flow_v424 as flow, photo_recognition_v705 as p705
    from jarvis_hw import photo_retry_v709 as r1, curated_photo_review_v709 as r5
    from jarvis_hw.transfer import write_new
    from jarvis_hw.workflow import read_input
    from jarvis_hw.rank import Catalog, identity_tokens
    # Reject known development material *before* allocating session storage.
    raw = read_input(photo)
    flow.auto.photo_image(raw,flow.auto.freeze(pilot))
    r1.reject_development(raw)
    session = Path(tempfile.mkdtemp(prefix='PIERWSZE_ROZPOZNANIE_V709_',dir=pilot.parent))
    print('KATALOG SESJI: '+str(session),flush=True)
    info = flow.run(pilot,photo,session/'native')
    rr,d = flow.verify(pilot,session/'native/prepared',info['prepared_sha256'],
                       session/'native/result',info['result_sha256'])
    if rr['mode'] != 'native_runner':
        raise ValueError('Brak natywnego OCR.')
    frozen = session/'native/prepared/source.image'
    if read_input(frozen) != raw:
        raise ValueError('Zdjęcie zmieniło się podczas przygotowania.')
    a,_ = p705.build(d,rr['desk_sha256'],frozen,pilot/r1.CAT,pilot/r1.REFS)
    ah = flow.sha(a)
    write_new(session/'assignment.json',a)
    retry = r1.retry(pilot,frozen,a,ah,session/'retry',engine='apple')
    im = r1.checked_assignment(a,ah,raw)
    r5.checked_retry(retry,flow.sha(retry),a,ah)
    if inspect(pilot,patches) != initial:
        raise ValueError('Pilot zmienił się podczas próby.')
    return finish_panel(pilot,session,im,a,retry)


def finish_panel(pilot,session,im,a,retry,*,reused=False,source_session=None):
    from jarvis_hw import apple_photo_flow_v424 as flow, photo_retry_v709 as r1
    from jarvis_hw import apple_review_v399 as apple
    from jarvis_hw.rank import Catalog, identity_tokens
    from jarvis_hw.transfer import write_new
    cat=Catalog(pilot/r1.CAT)
    hints=numeric_gap_hints(a,retry,cat,identity_tokens)
    labels=recover_labels(im,a,apple.Index(cat),flow.auto.proposals)
    page=render(im,a,retry,hints=hints,recovered=labels,reused=reused)
    flow.write_blob(session/'review.html',page.encode('utf-8'))
    write_new(session/'recovered_labels.json',dict(schema='jarvis-cz9-label-recovery-v1',
              source_sha256=a['source_sha256'],assignment_sha256=flow.sha(a),
              labels=labels,physical_detection=False,**FLAGS))
    summary=dict(native_runner_completed=True,retry_executed=retry['executed'],
                 reused_native_ocr=reused,new_native_ocr=not reused,
                 source_photo_sha256=a['source_sha256'],
                 detected_regions=len(a['cards']),
                 baseline_suggestions=sum(c['name_review']['preferred_review_name'] is not None for c in a['cards']),
                 after_retry_suggestions=sum(r['preferred_review_name'] is not None for r in retry['rows']),
                 additional_numeric_gap_hints=len(hints),
                 unassigned_ocr=len(a['unassigned']),
                 unassigned_catalog_label_regions=len(labels),
                 edge_context_proposals=sum(r['edge_context_box'] is not None for r in labels),
                 labels_with_literal_or_year_alias=sum(any(c['exact_tiles'] for c in r['candidates']) for r in labels),
                 label_recovery_is_physical_detection=False,
                 visual_reference_ranking=False,field_accuracy_measured=False,
                 full_regression_tested=False,native_origin_attested=False,
                 panel=str(session/'review.html'),**FLAGS)
    if reused:summary['original_session']=str(source_session)
    write_new(session/'complete.json',summary)
    return summary


def recover_session(pilot,patches,script,source_session,expected_photo):
    """Replay the local evidence without calling Swift, changing the pilot or original session."""
    runtime_guard()
    inspect,initial=preflight(pilot,patches,script)
    sys.path.insert(0,str(pilot/APP))
    from jarvis_hw import apple_photo_flow_v424 as flow, photo_recognition_v705 as p705
    from jarvis_hw import photo_retry_v709 as r1, curated_photo_review_v709 as r5
    from jarvis_hw.workflow import read_input,digest
    from jarvis_hw.transfer import hash_ok
    if (source_session.is_symlink() or source_session.parent.resolve()!=pilot.parent.resolve()
            or not source_session.name.startswith('PIERWSZE_ROZPOZNANIE_V709_')):
        raise ValueError('Niezgodny katalog wcześniejszej sesji.')
    flow.private_dir(source_session)
    old=flow.local_json(source_session/'complete.json')
    if old.get('native_runner_completed') is not True or any(old.get(k) is not False for k in FLAGS):
        raise ValueError('Brak zakończonej bezpiecznej sesji.')
    native=flow.private_dir(source_session/'native')
    prepared=native/'prepared';result=native/'result'
    frozen=prepared/'source.image'
    raw=flow.local_bytes(frozen)
    if not hash_ok(expected_photo) or digest(raw)!=expected_photo:
        raise ValueError('SHA256 zdjęcia nie zgadza się z oczekiwanym.')
    rr,d=flow.verify(pilot,prepared,flow.sha(flow.local_json(prepared/'prepared.json')),
                     result,flow.sha(flow.local_json(result/'result.json')))
    if rr['mode']!='native_runner':raise ValueError('Nie była to sesja natywnego runnera.')
    a,_=p705.build(d,rr['desk_sha256'],frozen,pilot/r1.CAT,pilot/r1.REFS)
    if a!=flow.local_json(source_session/'assignment.json'):
        raise ValueError('Przypisania nie można odtworzyć.')
    ah=flow.sha(a);im=r1.checked_assignment(a,ah,raw)
    retry_dir=flow.private_dir(source_session/'retry')
    retry=flow.local_json(retry_dir/'retry_review.json')
    r5.checked_retry(retry,flow.sha(retry),a,ah)
    plan=flow.local_json(retry_dir/'plan.json')
    reads=flow.local_json(retry_dir/'raw.json')
    jobs=r1.profile_plan(a,ah,raw)
    rows=[row for row,data in jobs]
    if plan!=dict(schema=r1.SCHEMA,assignment_sha256=ah,rows=rows,**r1.FLAGS):
        raise ValueError('Plan retry niezgodny.')
    for row,data in jobs:
        if flow.local_bytes(retry_dir/(row['id']+'.png'))!=data:
            raise ValueError('Niezgodne obrazy retry.')
    replay=r1.reconcile(a,ah,raw,rows,reads,pilot/r1.CAT)
    replay.update(engine='apple',executed=bool(rows),native_runner_claim=bool(rows),
                  native_origin_attested=False,independence_verified=False)
    if retry!=replay:raise ValueError('Retry nie można odtworzyć.')
    if (old.get('detected_regions')!=len(a['cards']) or old.get('retry_executed')!=retry['executed']
            or inspect(pilot,patches)!=initial):raise ValueError('Niezgodny stan sesji lub pilota.')
    session=Path(tempfile.mkdtemp(prefix='ODCZYT_PREMIUM_V709_',dir=pilot.parent))
    print('KATALOG ODZYSKU: '+str(session),flush=True)
    return finish_panel(pilot,session,im,a,retry,reused=True,source_session=source_session)


class SelfTest(unittest.TestCase):
    def fixture(self):
        from PIL import Image
        im = Image.new('RGB',(90,60),'red')
        a = dict(cards=[dict(index=1,pixel_box=[1,1,80,50],name_review=dict(preferred_review_name=None),
                             observations=[dict(text='<script>alert(1)</script>')])],unassigned=[])
        r = dict(rows=[dict(index=1,preferred_review_name='Model A',candidates=['Model A','<img onerror=bad>'],
                           observations=[dict(text='MODEL A')])],unassigned=[])
        return im,a,r
    def test_render(self):
        im,a,r=self.fixture()
        s=render(im,a,r,historical=True)
        for needle in ('Odtworzenie historyczne','Nowa sugestia OCR','Model A','data:image/jpeg;base64,','&lt;script&gt;','&lt;img onerror=bad&gt;','Ranking wizualny'):
            self.assertIn(needle,s)
        self.assertNotIn('<script>',s);self.assertNotIn('<img onerror=bad>',s)
    def test_missing_retry(self):
        im,a,r=self.fixture();r['rows']=[]
        with self.assertRaises(ValueError):render(im,a,r)
    def test_duplicate_retry(self):
        im,a,r=self.fixture();r['rows']*=2
        with self.assertRaises(ValueError):render(im,a,r)
    def test_empty(self):
        im,a,r=self.fixture();a['cards']=[];r['rows']=[]
        self.assertIn('Wykryte obszary: 0',render(im,a,r))
    @staticmethod
    def gap_fixture():
        from types import SimpleNamespace
        def row(n):return dict(name=n)
        cat=SimpleNamespace(names={'one':dict(eligible=[row('Brand 123 Longname T')],excluded=[])})
        tok=lambda x:x.lower().split()
        obs=[dict(id='A',tile='full',text='BRAND ABC LONGNAME T',confidence=.9,box=[.1,.2,.9,.3]),
             dict(id='B',tile='tile1',text='XX LONGNAME T',confidence=.9,box=[.5,.21,.9,.29])]
        return cat,tok,obs
    def test_numeric_gap_review_only(self):
        cat,tok,o=self.gap_fixture()
        h=gap_hint(o,numeric_gap_index(cat,tok),tok)
        self.assertEqual(h['name'],'Brand 123 Longname T')
        self.assertFalse(h['confirmed']);self.assertFalse(h['independent_reads'])
    def test_numeric_gap_conflicting_digits(self):
        cat,tok,o=self.gap_fixture()
        o.append(dict(o[0],id='C',text='BRAND 456 LONGNAME T'))
        self.assertIsNone(gap_hint(o,numeric_gap_index(cat,tok),tok))
    def test_numeric_gap_excluded_competitor(self):
        cat,tok,o=self.gap_fixture()
        cat.names['two']=dict(eligible=[],excluded=[dict(name='Brand 456 Longname T')])
        self.assertIsNone(gap_hint(o,numeric_gap_index(cat,tok),tok))
    def test_numeric_gap_scope_unresolved(self):
        cat,tok,o=self.gap_fixture()
        cat.names['one']['excluded']=[dict(name='Brand 123 Longname T')]
        self.assertIsNone(gap_hint(o,numeric_gap_index(cat,tok),tok))
    def test_numeric_gap_needs_overlapping_other_crop(self):
        cat,tok,o=self.gap_fixture();idx=numeric_gap_index(cat,tok)
        self.assertIsNone(gap_hint(o[:1],idx,tok))
        self.assertIsNone(gap_hint([o[0],dict(o[1],tile='full')],idx,tok))
        self.assertIsNone(gap_hint([o[0],dict(o[1],box=[.5,.5,.9,.6])],idx,tok))
        self.assertIsNone(gap_hint([o[0],dict(o[1],text=o[0]['text'])],idx,tok))
    def test_numeric_gap_preserves_existing(self):
        cat,tok,o=self.gap_fixture()
        a=dict(cards=[dict(index=1,name_review=dict(candidates=['Existing']),observations=o)])
        r=dict(rows=[dict(index=1,candidates=['Existing'],preferred_review_name=None,observations=[])])
        self.assertEqual(numeric_gap_hints(a,r,cat,tok),{})
        a['cards'][0]['name_review']['candidates']=[]
        r['rows'][0]['candidates']=[]
        self.assertEqual(numeric_gap_hints(a,r,cat,tok)[1]['name'],'Brand 123 Longname T')
    def test_numeric_gap_wrong_length_and_no_suffix(self):
        cat,tok,o=self.gap_fixture();idx=numeric_gap_index(cat,tok)
        self.assertIsNone(gap_hint([dict(o[0],text='BRAND AB LONGNAME T'),o[1]],idx,tok))
        self.assertIsNone(gap_hint([dict(o[0],text='BRAND ABC LONGNAME X'),o[1]],idx,tok))
    def test_numeric_gap_panel_label(self):
        im,a,r=self.fixture()
        h=dict(name='Brand 123 Longname T',unread_number='123',primary_text='ABC',support_text='Longname T')
        page=render(im,a,r,hints={1:h},historical=True)
        self.assertIn('Dodatkowa sugestia katalogowa (niepotwierdzona)',page)
        self.assertIn('odtworzony z katalogu, nie odczytany ze zdjęcia',page)
    def test_edge_context_not_count(self):
        from PIL import Image,ImageDraw
        im=Image.new('RGB',(300,200),'black')
        ImageDraw.Draw(im).rectangle((60,15,239,144),fill='white')
        box=[.35,.58,.65,.64]
        context=edge_context(box,edge_profiles(im),im.size,[])
        self.assertIsNotNone(context)
        self.assertLessEqual(context[0],105);self.assertGreaterEqual(context[2],195)
        self.assertIsNone(edge_context(box,edge_profiles(im),im.size,[[.40,.41,.60,.50]]))
        im=Image.new('RGB',(300,200),'blue')
        self.assertIsNone(edge_context(box,edge_profiles(im),im.size,[]))
    @staticmethod
    def label_fixture():
        from PIL import Image
        im=Image.new('RGB',(300,200),'black')
        obs=[dict(id='A',tile='full',text='MODEL A',confidence=.9,box=[.2,.3,.5,.4],reason='outside'),
             dict(id='B',tile='tile1',text='MODEL A',confidence=.8,box=[.2,.3,.5,.4],reason='outside'),
             dict(id='C',tile='full',text='MODEL A',confidence=.9,box=[.6,.6,.9,.7],reason='ambiguous')]
        def candidate():
            return dict(name='Model A',eligible=True,excluded=True,exact_tiles=['full'],approx_tiles=[])
        def proposals(index,items):
            return [dict(id='A0001',box=items[0]['box'],observations=items[:2],candidates=[candidate()]),
                    dict(id='A0002',box=items[2]['box'],observations=items[2:],candidates=[candidate()])]
        return im,dict(cards=[],unassigned=obs),proposals
    def test_recover_preserves_geometry_and_scope(self):
        import copy
        im,a,proposals=self.label_fixture();original=copy.deepcopy(a)
        rows=recover_labels(im,a,None,proposals)
        self.assertEqual(a,original)
        self.assertEqual(len(rows),2)
        self.assertEqual(len(rows[0]['observations']),2)
        self.assertEqual(rows[1]['reasons'],['ambiguous'])
        self.assertTrue(rows[0]['candidates'][0]['excluded'])
        self.assertTrue(all(not r['confirmed'] and not r['physical_geometry_verified'] and r['preferred_review_name'] is None for r in rows))
        self.assertIsNone(rows[1]['edge_context_box'])
    def test_recover_no_dropped_or_duplicate_reads(self):
        im,a,proposals=self.label_fixture()
        with self.assertRaises(ValueError):recover_labels(im,a,None,lambda i,o:[])
        a['unassigned'].append(a['unassigned'][0])
        with self.assertRaises(ValueError):recover_labels(im,a,None,proposals)
    def test_recovery_panel_separate(self):
        im,a,proposals=self.label_fixture()
        rows=recover_labels(im,a,None,proposals)
        page=render(im,a,dict(rows=[],unassigned=[]),recovered=rows,reused=True)
        for marker in ('Wykryte obszary: 0','Odzyskane etykiety OCR: 2','zakres mieszany','bez nowego OCR','Fragment napisu'):
            self.assertIn(marker,page)
    def test_recovery_empty_or_no_match(self):
        from PIL import Image
        im=Image.new('RGB',(30,30))
        self.assertEqual([],recover_labels(im,dict(unassigned=[]),None,lambda i,o:[]))
        _,a,_=self.label_fixture()
        self.assertEqual([],recover_labels(im,a,None,lambda i,o:[dict(observations=o,candidates=[])]))
    def test_split_label_exact_and_local(self):
        from types import SimpleNamespace
        tok=lambda x:x.lower().split()
        idx=SimpleNamespace(exact={('brand','model','roadster'):
            {'Brand Model Roadster':dict(name='Brand Model Roadster',eligible=True,excluded=False)}})
        a=dict(id='A',tile='full',text='BRAND MODEL',confidence=.94,box=[.12,.40,.36,.43],reason='outside')
        b=dict(id='B',tile='full',text='ROADSTER',confidence=.92,box=[.18,.432,.30,.462],reason='outside')
        rows=split_label_rows(idx,[a,b],tok)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['candidates'][0]['name'],'Brand Model Roadster')
        self.assertEqual([o['id'] for o in rows[0]['observations']],['A','B'])
        for q in (dict(b,tile='tile1'),dict(b,box=[.55,.432,.70,.462]),
                  dict(b,text='ROADSTXR'),dict(b,box=[.18,.7,.30,.73]),
                  dict(b,reason='ambiguous'),dict(b,confidence=.49)):
            self.assertEqual([],split_label_rows(idx,[a,q],tok))
    def test_bad_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.py';p.write_text('raise RuntimeError("must not execute")')
            with self.assertRaises(ValueError):preflight(Path(td),Path(td),p)
    def test_non_native(self):
        from unittest.mock import patch
        with patch.object(platform,'system',return_value='Linux'):
            with self.assertRaises(ValueError):runtime_guard()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    for key in ('pilot','patches','preflight','photo','recover-session'):
        p.add_argument('--'+key,type=Path)
    p.add_argument('--expected-photo-sha256')
    a=p.parse_args()
    if a.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SelfTest)).wasSuccessful() else 1
    if not all((a.pilot,a.patches,a.preflight)) or bool(a.photo)==bool(a.recover_session):
        p.error('Wymagane --pilot --patches --preflight i dokładnie jedno z --photo / --recover-session')
    if bool(a.recover_session)!=bool(a.expected_photo_sha256):
        p.error('--recover-session wymaga --expected-photo-sha256')
    try:
        # Keep terminal output concise; OCR contents remain in local session only.
        args=(a.pilot.absolute(),a.patches.absolute(),a.preflight.absolute())
        result=(recover_session(*args,a.recover_session.absolute(),a.expected_photo_sha256)
                if a.recover_session else scan(*args,a.photo.absolute()))
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as exc:
        print('STOP: '+type(exc).__name__+'; sesja bez complete.json nie jest zakończona.',file=sys.stderr)
        if isinstance(exc,ValueError):print(str(exc),file=sys.stderr)
        return 2

if __name__=='__main__':raise SystemExit(main())
