"""EBAY83: classify a supplied M1 diagnostic result without claiming attestation."""
import json
from .photo_acceptance import inputs
from .browse_preview import _pairs,_invalid_constant

def assess(text):
    if not isinstance(text,str) or len(text.encode())>200000:raise ValueError('Limit raportu 200 KB')
    r=json.loads(text,object_pairs_hook=_pairs,parse_constant=_invalid_constant)
    if not isinstance(r,dict) or set(r)!={'device','photo_test'}:raise ValueError('Raport ODBIOR_M1')
    d=r['device']; p=r['photo_test']; reasons=[]
    if not isinstance(d,dict):raise ValueError('Raport urządzenia')
    if d.get('system')!='Darwin' or d.get('architecture')!='arm64':reasons.append('Nie potwierdzono macOS Apple Silicon; model M1 wymaga osobnego sprawdzenia')
    if not isinstance(d.get('release'),dict) or d['release'].get('ok') is not True:reasons.append('Manifest wydania niezaliczony')
    if d.get('python_supported') is not True:reasons.append('Python nieobsługiwany')
    if d.get('swift_present') is not True:reasons.append('Brak Swift')
    if d.get('pillow_smoke') is not True:reasons.append('Brak potwierdzonego Pillow')
    expected,_=inputs(); count=None
    if not isinstance(p,dict) or p.get('native_ocr')!='executed':reasons.append('Nie wykonano natywnego OCR')
    else:
        rows=p.get('rows'); names={x['file']:x['code_candidate'] for x in expected}
        if not isinstance(rows,list) or len(rows)!=len(names) or any(not isinstance(x,dict) or x.get('file') not in names or x.get('expected_candidate')!=names[x['file']] or type(x.get('candidate_matches_reference')) is not bool for x in rows) or len({x['file'] for x in rows})!=len(names):raise ValueError('Niezgodne zdjęcia referencyjne')
        count=sum(x['candidate_matches_reference'] for x in rows)
        if count!=p.get('reference_match_count'):raise ValueError('Niezgodna liczba dopasowań')
        if any(x['candidate_matches_reference'] and x.get('observed_candidate')!=x.get('expected_candidate') for x in rows):raise ValueError('Sprzeczne dopasowanie')
        if count!=len(names):reasons.append('Nie wszystkie kandydaty zgodne z referencją')
    return {'status':'review_required' if reasons else 'supplied_report_consistent','reasons':reasons,'reference_matches':count,'independent_photo_test':False,'attested':False,'physical_model_verified':False,'market_verified':False}
if __name__=='__main__':
    import sys
    print(json.dumps(assess(sys.stdin.read()),ensure_ascii=False,indent=2))
