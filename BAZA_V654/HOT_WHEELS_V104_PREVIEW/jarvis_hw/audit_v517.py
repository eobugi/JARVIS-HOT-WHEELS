"""Check reference conservation before downstream processing."""
def verify(pre, grouped):
    keys=('input_references','excluded_parent','excluded_pixels','identity_decodes','identity_reuses')
    vals=[pre[k] for k in keys]+[grouped[k] for k in ('pixel_conflicts','pixel_duplicates','forwarded')]
    if any(type(x) is not int or x<0 for x in vals): raise ValueError('Invalid accounting')
    n,p,q,d,h,c,u,f=vals
    if n!=p+q+c+u+f or n!=d+h: raise ValueError('Reference accounting mismatch')
    return dict(pre,**grouped,accounting_verified=True,identity_accounting_verified=True,independent_validation=False)
