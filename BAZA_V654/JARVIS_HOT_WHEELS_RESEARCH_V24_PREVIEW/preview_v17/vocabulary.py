"""Provenance-aware local vocabulary. Never asserts product identity."""
import json
from pathlib import Path
from hashlib import sha256
from preview_v15.name_match import compact
ROOT=Path(__file__).resolve().parents[1]

def valid_name(s):
    if not isinstance(s,str) or not 1<=len(s.strip())<=180 or any(ord(c)<32 for c in s) or len(compact(s))<6:
        raise ValueError('Nieprawidłowa nazwa modelu')
    return s.strip()

def build(extra=None,include_development=False):
    groups={}
    def add(name,source):
        n=valid_name(name);k=compact(n);g=groups.setdefault(k,{'name':n,'sources':[]})
        if source not in g['sources']:g['sources'].append(source)
    p=ROOT/'examples/real_photos/observations.json'
    for r in json.loads(p.read_text()):add(r['casting'],{'kind':'historical_photo_observation','file':r['file'],'sha256':r['sha256']})
    p=ROOT/'examples/real_photos/variant_references.json'
    for r in json.loads(p.read_text()):add(r['casting'],{'kind':'historical_variant_reference','source':r['source'],'code':r['code']})
    if include_development:
        for n in json.loads((ROOT/'preview_v15/development_names.json').read_text()):add(n,{'kind':'development_v15'})
    if extra is not None:
        b=Path(extra).read_bytes()
        if len(b)>500000:raise ValueError('Za duży słownik')
        rows=json.loads(b)
        if not isinstance(rows,list) or len(rows)>5000:raise ValueError('Słownik: lista maks. 5000 wpisów')
        for r in rows:
            if not isinstance(r,dict) or set(r)!={'name','source'} or not isinstance(r['source'],str) or not 1<=len(r['source'].strip())<=500 or any(ord(c)<32 for c in r['source']):raise ValueError('Wymagana nazwa i źródło')
            add(r['name'],{'kind':'user_supplied_unverified','source':r['source'],'sha256':sha256(b).hexdigest()})
    return sorted(groups.values(),key=lambda g:compact(g['name']))
