"""Merge bounded, supplied Browse pages. No network, no sale inference."""
from dataclasses import asdict
import json
from .browse_preview import request_spec,snapshot
from .market_match import screen
from .profit import money

def merge(text,observed_at,source,car=None):
    if not isinstance(text,str) or len(text.encode())>2_000_000: raise ValueError('Limit 2 MB')
    from .browse_preview import _pairs,_invalid_constant
    pages=json.loads(text,object_pairs_hook=_pairs,parse_constant=_invalid_constant)
    if not isinstance(pages,list) or not 1<=len(pages)<=20: raise ValueError('1 do 20 stron')
    found={}; conflicts=set(); seen=set(); rejected=0
    for p in pages:
        if not isinstance(p,dict) or set(p)!={'query','response'}:raise ValueError('Wymagane query i response')
        spec=request_spec(p['query'],mode='both',limit=100)
        if spec['url'] in seen:raise ValueError('Powtórzone zapytanie')
        seen.add(spec['url']); s=snapshot(json.dumps(p['response']),spec,observed_at,source)
        rejected+=len(s.rejected)
        for o in s.offers:
            if o.item_id in found:
                if o!=found[o.item_id][0]:conflicts.add(o.item_id)
                found[o.item_id][1].append(p['query'])
            else:found[o.item_id]=(o,[p['query']])
    rows=[]
    for i,(o,qs) in found.items():
        row=asdict(o);row.update(queries=qs,conflict=i in conflicts,total=o.total(),screen=screen(car,o.title) if car else None)
        rows.append(row)
    rows.sort(key=lambda r:(r['conflict'],r['screen'] is not None and r['screen']['status']=='reject',r['total'] is None,money(r['total']) if r['total'] is not None else 0,r['item_id']))
    return dict(rows=rows,queries=len(seen),rejected=rejected,conflicts=len(conflicts),source=source,complete_market=False,sale_inference=False)
