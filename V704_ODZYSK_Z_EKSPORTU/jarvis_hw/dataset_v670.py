"""Strict, versioned offline dataset manifest. Labels remain user-supplied."""
import json,re
from .calibration_v595 import score as _score

def score(value):
    # Reject huge integer values before math.isfinite can overflow.
    return isinstance(value,(int,float)) and not isinstance(value,bool) and 0<=value<=1 and _score(value)

POLICY={'min_cases_per_class','min_collections_per_class','min_precision','max_unknown_false_accept','min_accepted','distance','max_comparisons'}
CASE={'id','file','source_sha256','collection_id','truth','label_reviewed','single_object'}
REF={'file','sha256','parent_sha256','collection_id','source','variant','reviewed'}

def _pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out: raise ValueError('duplicate JSON key')
        out[key]=value
    return out

def _constant(value): raise ValueError('nonfinite JSON value')

def _fields(obj, keys):
    if not isinstance(obj,dict) or set(obj)!=keys: raise ValueError('invalid manifest fields')

def _text(s):
    return isinstance(s,str) and 0<len(s)<=512 and s.strip()==s and all(ord(c)>=32 and not 0xD800<=ord(c)<=0xDFFF for c in s)

def _hash(s): return isinstance(s,str) and re.fullmatch('[0-9a-f]{64}',s) is not None

def parse(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=1_000_000: raise ValueError('manifest byte limit')
    try: data=json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_constant)
    except (UnicodeError,RecursionError) as e: raise ValueError('invalid manifest encoding or nesting') from e
    _fields(data,{'schema','calibration','holdout','references','thresholds','policy'})
    if data['schema']!='jarvis-hw-evaluation-1': raise ValueError('unknown schema')
    a,b,refs=(data[k] for k in ('calibration','holdout','references'))
    if any(not isinstance(x,list) or not x for x in (a,b,refs)) or len(a)+len(b)>80 or len(refs)>64: raise ValueError('dataset count limit')
    for row in a+b:
        _fields(row,CASE)
        if not all(_text(row[k]) for k in ('id','file','collection_id')) or not _hash(row['source_sha256']): raise ValueError('invalid case identity')
        if row['truth'] is not None and not _text(row['truth']): raise ValueError('invalid label')
        if row['label_reviewed'] is not True or row['single_object'] is not True: raise ValueError('reviewed single object required')
    for row in refs:
        _fields(row,REF)
        if not all(_text(row[k]) for k in ('file','collection_id','source','variant')) or not all(_hash(row[k]) for k in ('sha256','parent_sha256')) or type(row['reviewed']) is not bool: raise ValueError('invalid reference')
    t=data['thresholds']; p=data['policy']
    if not isinstance(t,list) or not 1<=len(t)<=128 or not all(score(x) for x in t): raise ValueError('invalid thresholds')
    if not isinstance(p,dict) or not set(p)<=POLICY: raise ValueError('invalid policy fields')
    for k,v in p.items():
        if k in ('min_precision','max_unknown_false_accept'):
            if not score(v): raise ValueError('invalid policy ratio')
        else:
            lo,hi={'distance':(0,64),'max_comparisons':(1,1_000_000),'min_accepted':(1,80),'min_cases_per_class':(1,80),'min_collections_per_class':(1,80)}[k]
            if type(v) is not int or not lo<=v<=hi: raise ValueError('invalid policy integer')
    return data
