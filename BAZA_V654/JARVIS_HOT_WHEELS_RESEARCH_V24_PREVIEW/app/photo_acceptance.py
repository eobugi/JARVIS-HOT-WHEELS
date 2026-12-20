"""EBAY72: independent acceptance report for the supplied photographs, no data writes."""
from pathlib import Path
import json
from . import vision_local,photo_compare
from .research_workbench import manifest
from .market_match import norm

ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
def inputs(root=ROOT):
    rows=json.loads((root/'observations.json').read_text(encoding='utf-8'))
    files=[(r['file'],(root/r['file']).read_bytes()) for r in rows]
    actual=manifest(files)
    if len(rows)!=10 or any(a['file']!=r['file'] or a['sha256']!=r['sha256'] for a,r in zip(actual,rows)):raise ValueError('Niezgodny zestaw fotografii')
    return rows,files

def evaluate(expected,results):
    byfile={r['observation']['file']:r for r in results}
    if len(byfile)!=len(expected) or len(results)!=len(expected) or set(byfile)!={r['file'] for r in expected}:raise ValueError('Brak pełnego wyniku OCR')
    out=[]
    for r in expected:
        x=byfile[r['file']];ob=x['observation']
        if ob['sha256']!=r['sha256']:raise ValueError('Niezgodny hash fotografii')
        same=bool(ob['casting']) and norm(ob['casting'])==norm(r['casting']) and ob['code_candidate']==r['code_candidate']
        out.append({'file':r['file'],'expected_candidate':r['code_candidate'],'observed_candidate':ob['code_candidate'],'candidate_matches_reference':same,'reason':x['reason'],'physical_confirmation':False})
    return out

def run():
    expected,files=inputs(); result={'photos':len(files),'native_ocr':'not_run','rows':[],'reference_match_count':None,'same_file_comparison':'not_run','physical_confirmation':False,'independent_photo_test':False}
    try:
        out=evaluate(expected,vision_local.native(files));result.update(native_ocr='executed',rows=out,reference_match_count=sum(x['candidate_matches_reference'] for x in out))
    except (ValueError,OSError) as exc:result['ocr_blocker']=str(exc)
    try:
        matches=sum(photo_compare.rank(blob,files)[0]['label']==name for name,blob in files);result['same_file_comparison']={'rank1':matches,'total':len(files),'independent_photo_test':False}
    except (ValueError,OSError) as exc:result['comparison_blocker']=str(exc)
    return result
