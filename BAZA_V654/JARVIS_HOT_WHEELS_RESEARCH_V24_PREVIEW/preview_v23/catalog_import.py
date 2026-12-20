"""Offline CSV conversion; provenance is supplied, not independently verified."""
import csv,io,json
from pathlib import Path
from preview_v17.vocabulary import valid_name
from preview_v15.name_match import compact

def convert(blob):
    if len(blob)>500000:raise ValueError('CSV too large')
    reader=csv.DictReader(io.StringIO(blob.decode('utf-8-sig')),delimiter=';')
    if reader.fieldnames!=['name','source']:raise ValueError('Expected name;source')
    out=[];seen=set()
    for i,r in enumerate(reader,1):
        if i>5000 or set(r)!={'name','source'} or None in r.values():raise ValueError('Invalid row')
        name=valid_name(r['name']);source=r['source'].strip()
        if not source or len(source)>500 or any(ord(c)<32 for c in source):raise ValueError('Source required')
        k=(compact(name),source)
        if k not in seen:out.append(dict(name=name,source=source));seen.add(k)
    if not out:raise ValueError('Empty catalog')
    return out

def write(source,target):
    rows=convert(Path(source).read_bytes());payload=json.dumps(rows,ensure_ascii=False,indent=2).encode()
    if len(payload)>500000:raise ValueError('Converted catalog too large')
    with Path(target).open('xb') as f:f.write(payload)
    return len(rows)
