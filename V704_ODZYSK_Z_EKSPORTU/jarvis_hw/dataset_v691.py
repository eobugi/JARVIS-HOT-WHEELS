"""Prioritize a human-supplied catalog using reference counts, not holdout labels."""
from collections import Counter
from .dataset_v670 import _text


def priorities(spec, catalog):
    if not isinstance(catalog,list) or not 1<=len(catalog)<=512 or not all(_text(v) for v in catalog) or len(set(catalog))!=len(catalog):
        raise ValueError('invalid independent catalog')
    counts=Counter(r['variant'] for r in spec['references'] if r['reviewed'] is True)
    groups={v:set() for v in catalog}
    for r in spec['references']:
        if r['reviewed'] is True and r['variant'] in groups: groups[r['variant']].add(r['collection_id'])
    return [dict(variant=v, reviewed_references=counts[v], independent_declared_collections=len(groups[v])) for v in sorted(catalog,key=lambda v:(counts[v],len(groups[v]),v))]
