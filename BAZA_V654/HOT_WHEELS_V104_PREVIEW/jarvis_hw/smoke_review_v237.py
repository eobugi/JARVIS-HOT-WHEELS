"""Bind untrusted reports to an independently supplied release identity."""
import hashlib
import json
import re
from .smoke_report_v235 import parse
from .smoke_diagnosis_v236 import diagnose


def canonical(r):
    return json.dumps(r,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode('ascii')


def review(raw,expected_manifest,expected_count):
    if type(expected_manifest) is not str or not re.fullmatch('[a-f0-9]{64}',expected_manifest) or type(expected_count) is not int or not 1<=expected_count<=100000:
        raise ValueError('Invalid expected release identity')
    r = parse(raw)
    d = diagnose(raw)
    identity = 'unavailable' if 'state' in r else ('matched' if r['integrity']['manifest_sha256']==expected_manifest and r['integrity']['expected']==expected_count else 'mismatch')
    if identity == 'mismatch':
        d = {'primary':'WRONG_RELEASE','optional':[],'next':'USE_EXPECTED_RELEASE'}
    passed = identity=='matched' and r.get('smoke_passed') is True
    return {'report_sha256':hashlib.sha256(canonical(r)).hexdigest(),
            'release_identity':identity,'offline_pass_reported':passed,
            'apple_silicon_reported':r.get('runtime',{}).get('apple_silicon') is True,
            'catalog_pass_reported':passed and r.get('catalog_requested') is True,
            'diagnosis':d,'evidence':'unverified_operator_report','source_authenticated':False,
            'm1_native_verified':False,'physical_alarm_verified':False,'live_ebay_verified':False,
            'history':'PARTIAL'}
