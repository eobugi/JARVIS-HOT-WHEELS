"""Conservative structured result: no pass inferred from partial stdout."""
import json
from pathlib import Path

COUNTS=('ran','expected','failures','errors','skipped','expected_failures','unexpected_successes')

def unique_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError('duplicate key')
        out[key]=value
    return out

def classify(process,path,expected):
    if type(expected) is not int or expected < 1:raise ValueError('invalid expected count')
    if process['state']!='exited':return {'state':process['state']}
    if type(process.get('returncode')) is not int:return {'state':'incomplete'}
    try:
        path=Path(path)
        if path.stat().st_size>16384:raise ValueError('size')
        data=json.loads(path.read_bytes(),object_pairs_hook=unique_pairs)
        if not isinstance(data,dict):raise ValueError('shape')
        if set(data)!=set(COUNTS) or any(type(data[k]) is not int or data[k]<0 for k in COUNTS):raise ValueError('shape')
        if data['expected']!=expected or data['ran']!=expected:raise ValueError('incomplete')
        if sum(data[k] for k in COUNTS[2:])>data['ran']:raise ValueError('counts')
    except (OSError,ValueError,TypeError,KeyError):return {'state':'incomplete'}
    if process['returncode'] or any(data[k] for k in COUNTS[2:]):return {'state':'failed',**data}
    return {'state':'passed',**data}
