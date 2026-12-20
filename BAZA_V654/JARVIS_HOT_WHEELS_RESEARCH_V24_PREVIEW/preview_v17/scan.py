"""Scan arbitrary local photographs, retain raw OCR, never count physical stock."""
import json, tempfile, subprocess
from math import isfinite
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from app.group_photo import open_photo
from app.device_check import swift_path
from preview_v16.layout_labels import tiles, proposals, translate, box_valid
from preview_v15.name_match import compact
from preview_v17.vocabulary import valid_name
ROOT=Path(__file__).resolve().parents[1]

def prepare(blob):
    im=open_photo(blob);return im,list(tiles(im))

def native(parts):
    swift=swift_path()
    if swift is None:raise RuntimeError('Wymagany macOS i istniejący Swift; niczego nie instaluję')
    with tempfile.TemporaryDirectory() as d:
        paths=[]
        for name,_,im in parts:
            p=Path(d)/name;im.save(p);paths.append(str(p))
        r=subprocess.run([str(swift),str(ROOT/'preview_v16/vision_boxes.swift'),*paths],capture_output=True,timeout=240)
        if r.returncode:raise RuntimeError('Apple Vision: '+r.stderr.decode(errors='replace')[:2000])
        if len(r.stdout)>8_000_000:raise ValueError('Za duży wynik OCR')
        return json.loads(r.stdout)

# Only tolerate small boundary overshoots from Vision's floating point geometry.
OCR_EDGE_TOLERANCE=0.0001

def normalize_box(box):
    if not isinstance(box,list) or len(box)!=4 or any(type(x) not in (int,float) or not isfinite(x) or not -OCR_EDGE_TOLERANCE<=x<=1+OCR_EDGE_TOLERANCE for x in box):
        raise ValueError('Nieprawidłowy odczyt OCR')
    result=[min(1,max(0,x)) for x in box]
    if not box_valid(result):raise ValueError('Nieprawidłowy odczyt OCR')
    return result

def validate(raw,locations):
    if not isinstance(raw,list) or len(raw)!=len(locations):raise ValueError('Niepełny wynik OCR')
    raw=deepcopy(raw)
    seen=set()
    for r in raw:
        if not isinstance(r,dict) or r.get('file') not in locations or r['file'] in seen:raise ValueError('Nieznany lub powtórzony wycinek')
        seen.add(r['file'])
        if r.get('error'):raise RuntimeError('Apple Vision: '+str(r['error']))
        if not isinstance(r.get('lines'),list) or len(r['lines'])>1000:raise ValueError('Nieprawidłowa lista OCR')
        for l in r['lines']:
            if not isinstance(l,dict) or not isinstance(l.get('text'),str) or not 1<=len(l['text'])<=1000 or type(l.get('confidence')) not in (int,float) or not 0<=l['confidence']<=1:raise ValueError('Nieprawidłowy odczyt OCR')
            l['box']=normalize_box(l.get('box'))
    return raw

def analyze(blob,vocabulary,recognizer=None,matcher=None):
    im,parts=prepare(blob);locations={n:b for n,b,_ in parts}
    original=(native if recognizer is None else recognizer)(parts)
    raw=validate(original,locations)
    corrections=[dict(tile=r['file'],line=i,original_box=a['box'],normalized_box=b['box']) for o,r in zip(original,raw) for i,(a,b) in enumerate(zip(o['lines'],r['lines'])) if a['box']!=b['box']]
    names=[valid_name(r['name']) for r in vocabulary]
    if len(names)!=len(set(map(compact,names))):raise ValueError('Powtórzony model w słowniku')
    result=proposals(raw,locations,names,matcher=matcher)
    digest=sha256(blob).hexdigest()
    for i,r in enumerate(result,1):r['id']=digest[:16]+f'-L{i:04d}'
    # Preserve unclassified text (including low confidence) for review. Not a detected car.
    observations=[dict(tile=r['file'],text=l['text'],confidence=l['confidence'],box=translate(l['box'],locations[r['file']])) for r in raw for l in r['lines']]
    return dict(schema='jarvis-label-scan-v1',source_sha256=digest,width=im.width,height=im.height,
        vocabulary=vocabulary,tiles=locations,raw_ocr=original,ocr_edge_corrections=corrections,observations=observations,labels=result,
        native_ocr=recognizer is None,physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False)
