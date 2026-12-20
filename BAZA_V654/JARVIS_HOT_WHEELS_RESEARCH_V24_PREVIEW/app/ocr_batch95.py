"""Validate complete OCR response before selecting the recognized subset; never silently drop files."""
from .research_workbench import manifest,observations
import json

def partition(rows,uploads):
    expected={r['file']:r for r in manifest(uploads)}
    seen=set(); selected=[]; missing=[]
    for r in rows:
        ob=r['observation']; name=ob['file']
        if name in seen or name not in expected or ob['sha256']!=expected[name]['sha256']:
            raise ValueError('Niezgodny wynik OCR')
        seen.add(name)
        if ob['casting']: selected.append(ob)
        else: missing.append(r)
    if seen!=set(expected):raise ValueError('Brak pełnego wyniku OCR')
    chosen={r['file'] for r in selected}; subset=[(n,b) for n,b in uploads if n in chosen]
    if selected:observations(json.dumps(selected),subset)
    return selected,subset,missing
