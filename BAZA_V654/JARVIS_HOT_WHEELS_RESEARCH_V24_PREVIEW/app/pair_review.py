"""EBAY69: build and validate a front/back review packet, before importing anything."""
from pathlib import Path
from hashlib import sha256
import json,re
from .browse_preview import _pairs,_invalid_constant
from .research_workbench import manifest
from .intake import image_type

def prepare(mapping,uploads):
    if not 2<=len(uploads)<=80 or sum(len(b) for _,b in uploads)>60*1024*1024:raise ValueError('Limit zdjęć 80 / 60 MiB')
    pairs=json.loads(mapping,object_pairs_hook=_pairs,parse_constant=_invalid_constant)
    files=dict(uploads)
    if not isinstance(pairs,dict) or not 1<=len(pairs)<=40 or any(not isinstance(k,str) or not isinstance(v,str) for k,v in pairs.items()):raise ValueError('Mapa przód: tył')
    if len(files)!=len(uploads) or set(pairs)&set(pairs.values()) or len(set(pairs.values()))!=len(pairs) or set(files)!=set(pairs)|set(pairs.values()):raise ValueError('Wymagane rozłączne pary wszystkich zdjęć')
    seen=set()
    for n,b in uploads:
        if Path(n).name!=n or '\\' in n or not 0<len(b)<=12*1024*1024:raise ValueError('Nazwa/rozmiar zdjęcia')
        image_type(b);h=sha256(b).hexdigest()
        if h in seen:raise ValueError('Powtórzone zdjęcie')
        seen.add(h)
    front=manifest([(n,files[n]) for n in pairs]);result=[]
    for r in front:
        back=pairs[r['file']];result.append(dict(front=r['file'],back=back,front_sha256=r['sha256'],back_sha256=sha256(files[back]).hexdigest(),observation=r))
    return dict(pairs=result,mapping=pairs,observations=front,identity_confirmed=False)

def read_codes(packet,text):
    """Only compare typed transcriptions of rear labels. No code identification by OCR claim."""
    data=json.loads(text,object_pairs_hook=_pairs,parse_constant=_invalid_constant)
    if not isinstance(data,dict) or set(data)!=set(packet['mapping'].values()) or any(not isinstance(t,str) or len(t)>1000 for t in data.values()):raise ValueError('Tekst dla każdego tyłu')
    out=[]
    for p in packet['pairs']:
        codes=sorted(set(re.findall(r'(?<![A-Z0-9])[A-Z]{3}[0-9]{2}(?![A-Z0-9])',data[p['back']].upper())))
        out.append(dict(front=p['front'],back=p['back'],rear_codes=codes,confirmed=False))
    return out
