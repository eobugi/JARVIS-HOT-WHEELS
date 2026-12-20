"""Near-image retrieval, not vehicle classification. No automatic identity decisions."""
from pathlib import Path
from hashlib import sha256
from PIL import Image,ImageOps
from app.group_photo import open_photo
from preview_v16.layout_labels import box_valid
from preview_v17.vocabulary import valid_name
import json,math

def descriptor(im):
    # Spatial color and grayscale texture. Intended for similar framing only.
    im=ImageOps.fit(im.convert('RGB'),(24,24),method=Image.Resampling.LANCZOS)
    pix=list(im.get_flattened_data() if hasattr(im,'get_flattened_data') else im.getdata());g=im.convert('L');gray=list(g.get_flattened_data() if hasattr(g,'get_flattened_data') else g.getdata())
    color=[v/255 for p in pix for v in p]
    edges=[(gray[y*24+x+1]-gray[y*24+x])/255 for y in range(24) for x in range(23)]
    return color,edges

def distance(a,b):
    return .7*sum(abs(x-y) for x,y in zip(a[0],b[0]))/len(a[0])+.3*sum(abs(x-y) for x,y in zip(a[1],b[1]))/len(a[1])

def crop(im,box):
    if not isinstance(box,list) or not box_valid(box):raise ValueError('Invalid crop')
    l,t,r,b=box;coords=(int(l*im.width),int(t*im.height),math.ceil(r*im.width),math.ceil(b*im.height))
    if coords[2]-coords[0]<16 or coords[3]-coords[1]<16:raise ValueError('Crop too small')
    return im.crop(coords)

def load(manifest):
    p=Path(manifest);rows=json.loads(p.read_text());out=[];seen=set()
    if not isinstance(rows,list) or not 1<=len(rows)<=500:raise ValueError('Reference limit 1..500')
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'file','sha256','name','source','box'}:raise ValueError('Invalid reference')
        name=valid_name(row['name']);source=row['source'];f=row['file']
        if not isinstance(source,str) or not source.strip() or len(source)>500:raise ValueError('Reference source required')
        if not isinstance(f,str) or Path(f).name!=f or f in ('.','..'):raise ValueError('Reference must be local basename')
        path=p.parent/f
        if path.is_symlink() or not path.is_file() or path.stat().st_size>12*1024*1024:raise ValueError('Invalid reference file')
        blob=path.read_bytes();digest=sha256(blob).hexdigest()
        if digest!=row['sha256']:raise ValueError('Reference integrity mismatch')
        im=crop(open_photo(blob),row['box']);key=(digest,tuple(row['box']))
        if key in seen:raise ValueError('Duplicate reference crop')
        seen.add(key);out.append((dict(row),descriptor(im)))
    return out

def compare(im,refs,limit=3):
    d=descriptor(im);scores=sorted(((distance(d,v),r) for r,v in refs),key=lambda x:(x[0],x[1]['file']))
    return [dict(name=r['name'],file=r['file'],source=r['source'],sha256=r['sha256'],distance=round(s,6),confirmed=False) for s,r in scores[:limit]]
