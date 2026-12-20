"""Check conservation of reference counts through pre-curation."""
def audit(pre, grouped):
    if pre['input_references'] != pre['excluded_parent']+pre['excluded_pixels']+grouped['byte_conflicts']+grouped['byte_duplicates']+grouped['forwarded']:
        raise ValueError('Reference accounting mismatch')
    return dict(pre, **grouped, accounting_verified=True, independent_validation=False)
