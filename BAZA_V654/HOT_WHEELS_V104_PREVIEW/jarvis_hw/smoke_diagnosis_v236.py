"""Actionable fixed codes, no secrets, no inference of precise failure causes."""
from .smoke_report_v235 import parse


def diagnose(raw):
    r = parse(raw)
    if 'state' in r:
        return {'primary':'LOCAL_ERROR', 'optional':[], 'next':'CHECK_COMMAND_AND_MANIFEST'}
    i, rt = r['integrity'], r['runtime']
    optional = [code for k,code in [('apple_silicon','NATIVE_APPLE_SILICON_NOT_REPORTED'),
                ('pillow_available','PILLOW_NOT_FOUND'),('tesseract_on_path','TESSERACT_NOT_FOUND'),
                ('swift_on_path','SWIFT_NOT_FOUND')] if not rt[k]]
    if not i['complete']:
        primary,step = 'RELEASE_INTEGRITY_INCOMPLETE','VERIFY_FRESH_EXTRACTION'
    elif not rt['python_supported']:
        primary,step = 'PYTHON_UNSUPPORTED','CHECK_PYTHON_VERSION'
    elif not rt['sqlite']:
        primary,step = 'SQLITE_UNAVAILABLE','CHECK_PYTHON_SQLITE'
    elif not rt['tls_context']:
        primary,step = 'TLS_CONTEXT_FAILED','CHECK_PYTHON_TLS'
    elif not r['smoke_passed']:
        t = r['tasks'][-1]
        primary = t['task'].upper() + '_' + t['state'].upper()
        step = 'INVESTIGATE_' + t['task'].upper() + '_OFFLINE'
    else:
        primary,step = 'OFFLINE_SMOKE_REPORTED_PASS','NORMAL_SOUND_RETEST'
    return {'primary':primary,'optional':optional,'next':step}
