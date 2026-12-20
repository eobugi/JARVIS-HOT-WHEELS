"""Locate historical reference images by exact digest, never infer labels from filenames."""
from pathlib import Path
from hashlib import sha256
from PIL import Image,ImageOps
from .evidence import FLAGS,box_valid
import io,re,json

EXT={'.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff'}
MAX=12*1024*1024

def inventory(refs,roots):
    if not isinstance(refs,list) or not 1<=len(refs)<=500:raise ValueError('Reference limit')
    expected={}
    for i,r in enumerate(refs):
        if not isinstance(r,dict) or not isinstance(r.get('sha256'),str) or not re.fullmatch('[0-9a-f]{64}',r['sha256']) or not box_valid(r.get('box')) or not isinstance(r.get('name'),str) or not r['name'].strip() or not isinstance(r.get('source'),str) or not r['source'].strip():raise ValueError('Invalid reference')
        k=(r['sha256'],tuple(r['box']))
        if k in expected:raise ValueError('Duplicate reference')
        expected[k]=(i,r)
    wanted={k[0] for k in expected};found={};seen=set();errors=[];count=0
    for root in roots:
        root=Path(root)
        if not root.is_dir() or root.is_symlink():raise ValueError('Invalid root')
        for p in sorted(root.rglob('*')):
            if p.suffix.lower() not in EXT or not p.is_file() or p.is_symlink() or any(x.is_symlink() for x in p.parents) or p.resolve() in seen:continue
            seen.add(p.resolve());count+=1
            if count>20000:raise ValueError('Image inventory limit')
            if p.stat().st_size>MAX:errors.append(dict(path=str(p),reason='file_size_limit'));continue
            try:
                data=p.read_bytes();h=sha256(data).hexdigest()
                if h not in wanted:continue
                with Image.open(io.BytesIO(data)) as im:
                    if im.width*im.height>24_000_000 or getattr(im,'n_frames',1)!=1:raise ValueError('image_limit')
                    im.load();w,hp=ImageOps.exif_transpose(im).size
                found.setdefault(h,[]).append((str(p),w,hp))
            except (OSError,ValueError) as e:errors.append(dict(path=str(p),reason=str(e)))
    rows=[]
    for (h,b),(i,r) in expected.items():
        matches=[p for p,w,hp in found.get(h,[]) if (b[2]-b[0])*w>=16 and (b[3]-b[1])*hp>=16]
        rows.append(dict(index=i,name=r['name'],expected_sha256=h,box=r['box'],source=r['source'],paths=matches,status='hash_verified_reference_available' if matches else 'missing_or_unusable_reference',identity_confirmed=False))
    n=sum(bool(r['paths']) for r in rows)
    return dict(schema='jarvis-visual-inventory-v108',scanned_images=count,expected_references=len(rows),available_references=n,missing_references=len(rows)-n,rows=rows,errors=errors,trained_model_available=False,recognition_executed=False,independence_verified=False,**FLAGS)
