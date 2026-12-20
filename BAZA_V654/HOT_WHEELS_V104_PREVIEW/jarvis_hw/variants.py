"""V35: attach source-linked variant clues to candidate names, never approve a variant."""
import argparse,json,re
from math import isfinite
from urllib.parse import urlsplit
from .rank import identity_tokens,key
from .evidence import FLAGS
from .workflow import read_input,digest
from .transfer import write_new,hash_ok

def phrase(s):return ' '.join(identity_tokens(s))
def contains(text,term):
    p=phrase(term)
    return bool(p) and (' '+p+' ') in (' '+phrase(text)+' ')

def validate_refs(rows,*,strict_source=True):
    if not isinstance(rows,list) or len(rows)>20000:raise ValueError('Invalid variant references')
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or any(not isinstance(r.get(k),str) or not r[k].strip() for k in ('casting','code','source','series','color','year')) or not isinstance(r.get('series_no'),str) or not re.fullmatch('[A-Z0-9]{5}',r['code']) or not re.fullmatch('[0-9]{4}',r['year']) or not key(r['casting']):raise ValueError('Invalid source-linked variant reference')
        u=urlsplit(r['source'])
        if u.scheme not in ('https','http') or not u.hostname or u.username or u.password:raise ValueError('Invalid reference URL')
        if any(not isinstance(r.get(k,''),str) for k in ('collector_no','markings')):raise ValueError('Invalid optional variant field')
        identity=(key(r['casting']),r['code'],r['source'])
        if not strict_source:identity+=tuple(r.get(k,'') for k in ('casting','year','series','series_no','color','markings','collector_no'))
        if identity in seen:raise ValueError('Duplicate reference')
        seen.add(identity)
    return rows

def load_refs(path):
    blob=read_input(path);rows=json.loads(blob)
    return validate_refs(rows),digest(blob)

def validate_report(report,refs_hash):
    if not isinstance(report,dict) or report.get('schema')!='jarvis-candidate-audit-v1' or any(report.get(k) is not False for k in FLAGS) or not hash_ok(report.get('source_sha256')) or not hash_ok(refs_hash):raise ValueError('Invalid candidate report')
    rows=report.get('rows');ids=set()
    if not isinstance(rows,list) or len(rows)>10000:raise ValueError('Invalid candidate rows')
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id'] or row['id'] in ids:raise ValueError('Invalid or duplicate candidate row ID')
        ids.add(row['id']);observations=row.get('observations');candidates=row.get('candidates')
        if not isinstance(observations,list) or not isinstance(candidates,list):raise ValueError('Invalid candidate observations')
        oids=set()
        for o in observations:
            if not isinstance(o,dict) or not isinstance(o.get('id'),str) or not o['id'] or o['id'] in oids or not isinstance(o.get('text'),str) or type(o.get('confidence')) not in (int,float) or not isfinite(o['confidence']) or not 0<=o['confidence']<=1:raise ValueError('Invalid or duplicate OCR observation')
            oids.add(o['id'])
        if any(not isinstance(c,dict) or not isinstance(c.get('name'),str) or not key(c['name']) for c in candidates):raise ValueError('Invalid candidate name')

def codes(text):
    return {m.group().upper() for m in re.finditer(r'(?<!\w)[A-Za-z0-9]{5}(?!\w)',text)}

def ordinals(text):
    return {(int(m[1]),int(m[2])) for m in re.finditer(r'(?<![\w/])([0-9]{1,3})/([0-9]{1,3})(?![\w/])',text) if 0<int(m[1])<=int(m[2])}

def ordinal_conflict(numbers,term):
    expected=ordinals(term)
    return bool(len(expected)==1 and any(x[1]==next(iter(expected))[1] and x not in expected for x in numbers))

def inspect(report,refs,refs_hash):
    validate_report(report,refs_hash);validate_refs(refs,strict_source=False)
    by={}
    for r in refs:by.setdefault(key(r['casting']),[]).append(r)
    known_codes={r['code'] for r in refs};out=[]
    for row in report['rows']:
        observations=[o for o in row['observations'] if o['confidence']>=.5 and not o.get('components')]
        # Only exact tokens already known to the supplied reference list count as code cues.
        observed_codes={c for o in observations for c in codes(o['text']) if c in known_codes}
        numbers={n for o in observations for n in ordinals(o['text'])}
        options=[]
        for c in row['candidates'][:3]:
            for ref in by.get(key(c['name']),[]):
                evidence={};conflicts=[]
                def hits(pred):return [dict(observation_id=o['id'],text=o['text'],confidence=o['confidence']) for o in observations if pred(o['text'])]
                for field,term in [('code',ref['code']),('series',ref['series']),('series_no',ref['series_no']),('collector_no',ref.get('collector_no',''))]:
                    if not term:continue
                    h=hits(lambda text: term in codes(text) if field=='code' else bool(ordinals(term)&ordinals(text)) if field in ('series_no','collector_no') and ordinals(term) else bool(re.search(r'(?<!\w)'+re.escape(term)+r'(?!\w)',text,re.I)) if field in ('series_no','collector_no') else contains(text,term))
                    if h:evidence[field]=h
                if observed_codes-{ref['code']}:conflicts.append('different_or_multiple_known_codes')
                if ordinal_conflict(numbers,ref['series_no']):conflicts.append('different_or_multiple_series_numbers')
                if ordinal_conflict(numbers,ref.get('collector_no','')):conflicts.append('different_or_multiple_collector_numbers')
                options.append({'candidate_name':c['name'],'reference':ref,'ocr_agreements':evidence,'conflicts':conflicts,'requires_visual_review':['color','year','package','condition','physical_product_code'],'confirmed':False})
        options.sort(key=lambda x:(len(x['conflicts']),-len(x['ocr_agreements']),x['reference']['code']))
        out.append({'id':row['id'],'options':options,'status':'review_required' if options else 'no_local_reference','unresolved_codes':sorted(observed_codes),'visible_ordinals':sorted(f'{a}/{b}' for a,b in numbers),'variant_confirmed':False})
    return {'schema':'jarvis-variant-evidence-v35','source_sha256':report['source_sha256'],'references_sha256':refs_hash,'reference_freshness_verified':False,'rows':out,**FLAGS}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report');p.add_argument('--references',required=True);p.add_argument('--out',required=True);a=p.parse_args();refs,h=load_refs(a.references);write_new(a.out,inspect(json.loads(read_input(a.report)),refs,h))
if __name__=='__main__':main()
