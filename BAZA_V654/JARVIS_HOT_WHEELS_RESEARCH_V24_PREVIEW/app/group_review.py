"""Crop OCR, report all positions; no automatic variant or quantity confirmation."""
from .group_packet import read
from . import vision_local
from .research_workbench import manifest
from .variant_reference import lookup
from .market_match import model_tokens


def review(packet,recognize=None):
    m,parts=read(packet);uploads=[(r['file'],b) for r,b in parts]
    result=(vision_local.native if recognize is None else recognize)(uploads)
    byname={r['file']:r for r in manifest(uploads)};seen=set();rows=[]
    if not isinstance(result,list) or len(result)!=len(parts):raise ValueError('Brak pełnego wyniku OCR wycinków')
    for entry in result:
        ob=entry['observation'];n=ob['file']
        if n not in byname or n in seen or ob['sha256']!=byname[n]['sha256']:raise ValueError('Niezgodny wycinek OCR')
        seen.add(n);name=ob['casting'];refs=lookup(name) if name and model_tokens(name) else []
        rows.append(dict(file=n,sha256=ob['sha256'],name=name,series=ob['series'],ocr=entry['text'],candidate_codes=sorted({r['code'] for r in refs}),reason=entry['reason'],confirmed=False))
    rows.sort(key=lambda r:r['file'])
    return dict(schema='jarvis-group-ocr-v1',source_sha256=m['source_sha256'],rows=rows,recognized=sum(bool(r['name']) for r in rows),regions=len(rows),physical_count_confirmed=False,verified=False)
