"""Per-unit physical review: confirmed identity/state and new individual photo evidence."""
from pathlib import Path
from io import BytesIO
from PIL import Image
from .stock_verify_v72 import verify,blob
from .sold_evidence_v59 import validate_lot,iso
from .workflow import digest
from .transfer import encoded
from app.identify import FIELDS
from app.drafts import PACKAGE,CONDITION

def photo(path):
    p=Path(path)
    if not p.is_absolute() or p.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):raise ValueError('Absolute JPEG/PNG/WebP photo required')
    data=blob(p.parent,p.name,50*1024*1024)
    with Image.open(BytesIO(data)) as im:
        if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>40_000_000:raise ValueError('Unsupported image')
        im.verify()
    return dict(path=str(p),sha256=digest(data),size=len(data))

def prepare(root,decisions):
    stock=verify(root);p=stock['receipt'];session=stock['session'];cars={p['sku_map'][c.sku]:c for c in validate_lot(session['inputs']['lot'])}
    if not isinstance(decisions,dict) or set(decisions)!={'snapshot_sha256','as_of','rows'} or decisions['snapshot_sha256']!=stock['snapshot_sha256']:raise ValueError('Wrong review binding')
    if iso(decisions['as_of'])<iso(p['receipt']['received_on']):raise ValueError('Review predates receipt')
    rows=decisions['rows'];seen=set();photos=set();output=[]
    if not isinstance(rows,list) or len(rows)>len(cars):raise ValueError('Invalid reviews')
    for r in rows:
        if set(r)!={'sku','observations','note_de','photos','reviewed'} or r['reviewed'] is not True:raise ValueError('Explicit physical review required')
        sku=r['sku']
        if sku not in cars or sku in seen:raise ValueError('Unknown or repeated SKU')
        seen.add(sku);c=cars[sku]
        if r['observations']!={k:getattr(c,k) for k in FIELDS}:raise ValueError('Identity/state differs from receipt; resolve before draft')
        if c.package_condition not in PACKAGE or c.car_condition not in CONDITION:raise ValueError('Unsupported condition')
        note=r['note_de']
        if not isinstance(note,str) or not note.strip() or len(note)>1500:raise ValueError('Condition note required')
        paths=r['photos']
        if not isinstance(paths,list) or not 1<=len(paths)<=8:raise ValueError('One to eight individual photos required')
        evidence=[photo(f) for f in paths]
        for e in evidence:
            if e['sha256'] in photos:raise ValueError('Repeated individual photo across or within SKU')
            photos.add(e['sha256'])
        output.append(dict(sku=sku,observations=r['observations'],note_de=note.strip(),photos=evidence))
    return dict(schema='jarvis-item-review-v73',stock_sha256=digest(encoded(stock)),input=decisions,rows=output,pending=sorted(set(cars)-seen),physical_review_declared=True,source_verified=False,publish_permitted=False)

def validate(root,packet):
    if packet!=prepare(root,packet['input']):raise ValueError('Review or photos changed')
    return packet
