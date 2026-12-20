"""Actionable pre-purchase research gaps, using validated V60 evidence."""
from collections import defaultdict
from .price_coverage_v60 import coverage
from .sold_evidence_v59 import validate_lot,identity
from .transfer import encoded
from .workflow import digest
from app.search import ebay_url
from preview_v18.workflow import FIELDS

def gaps(lot,packets,as_of,*,max_age=90,min_sales=3):
    cov=coverage(lot,packets,as_of,max_age=max_age,min_sales=min_sales)
    cars=validate_lot(lot); by={c.sku:c for c in cars}; groups=defaultdict(list)
    for r in cov['rows']:groups[r['identity']].append(r)
    tasks=[]
    for key,rs in groups.items():
        c=by[rs[0]['sku']]; n=rs[0]['samples']; missing=max(0,min_sales-n)
        q='Hot Wheels '+c.casting+' '+c.product_code
        tasks.append(dict(identity=key,model=c.casting,code=c.product_code,condition=c.package_condition+'/'+c.car_condition,variant=c.variant,color=c.color,skus=[r['sku'] for r in rs],quantity=len(rs),samples=n,missing_sales=missing,search_url=ebay_url(q,True)))
    tasks.sort(key=lambda t:(t['missing_sales']==0,-t['quantity'], -t['missing_sales'],t['identity']))
    pending=[dict(id=r['id'],model=r['casting'],missing_fields=[f for f in FIELDS if not r[f]],requires_manual_identity_and_disposition=True) for r in lot['rows'] if r['status']=='pending']
    return dict(schema='jarvis-research-gaps-v63',lot_sha256=digest(encoded(lot)),coverage=cov,identity_tasks=tasks,pending_regions=pending,unidentified_quantity=lot['declared_quantity']-len(cars),source_verified=False,pricing_approved=False)
