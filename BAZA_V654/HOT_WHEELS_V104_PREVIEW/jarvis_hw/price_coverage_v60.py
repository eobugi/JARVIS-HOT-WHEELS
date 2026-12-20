"""Distinct individual sold comparisons; no listing ask prices or extrapolation."""
from collections import defaultdict,Counter
from decimal import Decimal, ROUND_HALF_UP
from statistics import median
from .sold_evidence_v59 import verify,validate_lot,identity,money,iso
from .transfer import encoded
from .workflow import digest

def coverage(lot,packets,as_of,*,max_age=90,min_sales=3):
    if type(max_age) is not int or not 1<=max_age<=365 or type(min_sales) is not int or not 2<=min_sales<=100 or not isinstance(packets,list) or len(packets)>100:raise ValueError('Invalid evidence policy')
    end=iso(as_of);cars=validate_lot(lot);rows=[];grouped=defaultdict(list);counts=Counter()
    for p in packets:
        if iso(p['as_of'])>end:raise ValueError('Future evidence packet')
        for r in verify(lot,p):counts[r['listing_id']]+=1;rows.append(r)
    excluded=[]
    for r in rows:
        why='repeated_listing' if counts[r['listing_id']]>1 else 'outside_age_window' if (end-iso(r['sold_date'])).days>max_age else None
        if why:excluded.append(dict(listing_id=r['listing_id'],identity=r['identity'],reason=why))
        else:grouped[r['identity']].append(r)
    result=[]
    for c in cars:
        samples=grouped[identity(c)];prices=sorted(money(r['item_eur']) for r in samples);eligible=len(prices)>=min_sales
        # Low/median/high observed item prices, not guaranteed resale estimates; no shipping included.
        stats=dict(low=str(prices[0]),median=str(median(prices).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)),high=str(prices[-1])) if eligible else None
        result.append(dict(sku=c.sku,identity=identity(c),model=c.casting,samples=len(prices),listing_ids=sorted(r['listing_id'] for r in samples),observed_item_eur=stats))
    priced=sum(r['observed_item_eur'] is not None for r in result)
    return dict(schema='jarvis-lot-coverage-v60',lot_sha256=digest(encoded(lot)),as_of=as_of,max_age=max_age,min_sales=min_sales,declared=lot['declared_quantity'],reviewed_distinct=len(cars),priced=priced,unpriced=lot['declared_quantity']-priced,rows=result,excluded=excluded,source_verified=False,physical_count_confirmed=False,pricing_approved=False)
