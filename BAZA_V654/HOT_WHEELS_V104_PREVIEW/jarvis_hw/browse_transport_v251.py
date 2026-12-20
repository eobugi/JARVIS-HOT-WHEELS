"""Strict bounded response decoding before any rows are consumed."""
import json,math

def decode_response(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=65536:raise ValueError('Response size/type')
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d:raise ValueError('Duplicate JSON key')
            d[k]=v
        return d
    def invalid(_):raise ValueError('Nonfinite JSON')
    try:result=json.loads(raw,object_pairs_hook=pairs,parse_constant=invalid)
    except (RecursionError,UnicodeError) as e:raise ValueError('Invalid JSON response') from e
    if not isinstance(result,dict):raise ValueError('Response object required')
    stack=[(result,0)]
    while stack:
        value,depth=stack.pop()
        if depth>64:raise ValueError('Response nesting limit')
        if isinstance(value,dict):stack.extend((v,depth+1) for v in value.values())
        elif isinstance(value,list):stack.extend((v,depth+1) for v in value)
        elif isinstance(value,float) and not math.isfinite(value):raise ValueError('Nonfinite JSON')
    return result
