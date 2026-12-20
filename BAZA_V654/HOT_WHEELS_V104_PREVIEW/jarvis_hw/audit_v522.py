from .audit_v517 import verify as previous

def verify(pre, grouped):
    result=previous(pre,grouped)
    a,b=pre['header_reads'],pre['header_reuses']
    if any(type(x) is not int or x<0 for x in (a,b)) or a+b!=pre['input_references'] or a!=pre['identity_decodes']:
        raise ValueError('Header accounting mismatch')
    return dict(result,header_accounting_verified=True)
