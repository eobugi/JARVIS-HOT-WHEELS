"""Check reference identity consistency before making review proposals."""
from collections import defaultdict

def conflicts(records):
    names=defaultdict(set)
    for r in records:
        name=r['variant'].strip().casefold()
        if not name: raise ValueError('Empty variant')
        names[r['sha256']].add(name)
    return {digest for digest, variants in names.items() if len(variants)>1}
