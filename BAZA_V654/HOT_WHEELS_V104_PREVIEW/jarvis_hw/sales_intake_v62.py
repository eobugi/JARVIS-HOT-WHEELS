"""Offline staging for user-authorized individual sale observations. No fetching."""
import csv,io
from .sold_evidence_v59 import HEADER,prepare,validate_lot,LocalCatalog,canonical_item,iso,screen
from .transfer import encoded
from .workflow import digest

FIELDS=HEADER+('kind',)
KINDS=('sold','sold_price_unknown','active','ended_unsold','auction','unavailable')

def stage(lot,text,as_of):
    iso(as_of); cat=LocalCatalog(validate_lot(lot))
    if not isinstance(text,str) or len(text)>300000:raise ValueError('Invalid source size')
    rd=csv.DictReader(io.StringIO(text.lstrip('\ufeff')),delimiter=';',strict=True)
    if tuple(rd.fieldnames or ())!=FIELDS:raise ValueError('Invalid header')
    rows=[]
    for i,r in enumerate(rd,1):
        if i>1000 or None in r or any(not isinstance(v,str) or len(v)>2000 for v in r.values()):raise ValueError('Invalid row')
        r={k:v.strip() for k,v in r.items()}; reasons=[]; key=None; identity=None
        try:
            _,key=canonical_item(r['url']); c=cat.get(r['sku']); match=screen(c,r['title']); identity=c.match_key()
            if r['kind'] not in KINDS:reasons.append('unknown_kind')
            elif r['kind']!='sold':reasons.append('not_actual_known_sale')
            else:
                f=io.StringIO();w=csv.DictWriter(f,fieldnames=HEADER,delimiter=';');w.writeheader();w.writerow({k:r[k] for k in HEADER})
                prepare(lot,f.getvalue(),as_of,reviewed=True)
            if match['status']=='reject':reasons.append('identity_conflict')
        except (ValueError,KeyError,TypeError) as e:reasons.append(str(e))
        rows.append(dict(id=f'S{i:04d}',row=r,listing_id=key,identity=identity,blockers=reasons))
    if not rows:raise ValueError('Empty intake')
    from collections import Counter
    counts=Counter(r['listing_id'] for r in rows if r['listing_id'] is not None)
    for r in rows:
        if r['listing_id'] and counts[r['listing_id']]>1:r['blockers'].append('duplicate_listing')
    return dict(schema='jarvis-sales-intake-v62',lot_sha256=digest(encoded(lot)),as_of=as_of,source_csv=text,rows=rows,source_verified=False,pricing_approved=False)

def verify(lot,p):
    if p!=stage(lot,p['source_csv'],p['as_of']):raise ValueError('Changed staging packet')
    return p['rows']

def accept(lot,p,decisions,*,human_reviewed=False):
    if human_reviewed is not True:raise ValueError('Explicit human review required')
    rows=verify(lot,p)
    if not isinstance(decisions,dict) or set(decisions)!={'stage_sha256','accepted'} or decisions['stage_sha256']!=digest(encoded(p)):raise ValueError('Decision not bound to stage')
    ids=decisions['accepted'];by={r['id']:r for r in rows}
    if not isinstance(ids,list) or not ids or any(not isinstance(i,str) or i not in by or by[i]['blockers'] for i in ids) or len(ids)!=len(set(ids)):raise ValueError('Invalid accepted rows')
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=HEADER,delimiter=';');w.writeheader()
    for i in ids:w.writerow({k:by[i]['row'][k] for k in HEADER})
    return prepare(lot,f.getvalue(),p['as_of'],reviewed=True)
