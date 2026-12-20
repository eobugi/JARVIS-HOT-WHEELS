"""Read-only explanation of price evidence coverage, not a price recommendation."""
from collections import defaultdict
from .valuation_bundle_v162 import verify

def summarize(bundle):
    result=verify(bundle); cov=result['coverage']; groups=defaultdict(list)
    for r in cov['rows']:groups[r['identity']].append(r)
    priced_groups=[g for g in groups.values() if g[0]['observed_item_eur'] is not None]
    all_ids={i for g in priced_groups for r in g for i in r['listing_ids']}
    return dict(mode=result['mode'],declared_units=cov['declared'],priced_units=cov['priced'],unpriced_units=cov['unpriced'],
                priced_identities=len(priced_groups),unique_priced_sale_observations=len(all_ids),
                reused_evidence_units=sum(len(g)-1 for g in priced_groups),excluded_observations=len(cov['excluded']),
                fixture_only=result['mode']=='fixture',source_authenticated=False,live_price_known=False,
                purchase_approved=False,automatic_bid=False,notification_sent=False)
