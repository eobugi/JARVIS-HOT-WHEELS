from .report_v518 import volume

def diagnostics(audit):
    return dict(volume(audit),header_reads=audit['header_reads'],header_reuses=audit['header_reuses'],header_scope='initial reference preflight only',speedup_verified=False)
