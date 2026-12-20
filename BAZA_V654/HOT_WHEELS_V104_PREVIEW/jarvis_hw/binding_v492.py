"""Check every proposal against the curated reference identities."""
def verify(row,refs):
    allowed={(r['sha256'],r['variant'].strip().casefold()):r.get('reviewed') is True for r in refs}
    for c in row.get('candidates',[]):
        key=(c.get('sha256'),str(c.get('variant','')).strip().casefold())
        if key not in allowed or (c.get('reviewed') and not allowed[key]):
            return dict(row,review_state='unbound_reference',confirmed=False,valuation_allowed=False)
    return dict(row,confirmed=False,valuation_allowed=False)
