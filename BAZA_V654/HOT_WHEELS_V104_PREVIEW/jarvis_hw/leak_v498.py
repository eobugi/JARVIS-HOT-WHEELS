"""Exclude pixel-identical query references even after lossless re-encoding."""
from .provenance_v490 import validate

def exclude(refs, query_identity):
    kept=[]; count=0
    for r in refs:
        if validate(r)==query_identity: count+=1
        else: kept.append(r)
    return kept,count
