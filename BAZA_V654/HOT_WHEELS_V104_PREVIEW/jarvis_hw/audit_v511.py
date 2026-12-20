"""Validate identity reuse accounting independently from grouping."""
from .audit_v507 import audit

def verify(pre, grouped):
    a=audit(pre,grouped)
    vals=[a[k] for k in ('identity_decodes','identity_reuses','input_references')]
    if any(type(x) is not int or x<0 for x in vals) or vals[0]+vals[1]!=vals[2]:
        raise ValueError('Identity accounting mismatch')
    return dict(a,identity_accounting_verified=True)
