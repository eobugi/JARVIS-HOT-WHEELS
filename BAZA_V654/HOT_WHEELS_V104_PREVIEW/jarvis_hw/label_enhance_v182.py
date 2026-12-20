"""Bounded review crops, preserving pixels/geometry and source provenance."""
import io,json,os,tempfile,shutil
from pathlib import Path
from PIL import Image,ImageOps,ImageFilter,ImageChops
from .label_quality_v180 import load
from .label_priority_v181 import plan
from .workflow import digest,read_input
from .transfer import encoded
from .evidence import FLAGS

MODES=('original','contrast','local_contrast')

def variants(crop):
    # Upscaling is for inspection only; cannot reconstruct missing letters.
    scale=min(4,720/max(crop.size)); size=tuple(max(1,round(n*scale)) for n in crop.size)
    rgb=crop.resize(size,Image.Resampling.LANCZOS);g=rgb.convert('L')
    # Mild local background subtraction, no synthetic text or model assumptions.
    background=g.filter(ImageFilter.GaussianBlur(radius=max(2,min(g.size)/7)))
    local=ImageChops.subtract(g,background,scale=1,offset=128)
    return {'original':rgb,'contrast':ImageOps.autocontrast(g,cutoff=1),'local_contrast':ImageOps.autocontrast(local,cutoff=1)}


def build(blob,report,out,limit=24):
    out=Path(out)
    if out.exists() or out.is_symlink():raise FileExistsError(out)
    p=plan(blob,report,limit);im=load(blob,report)
    out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix='.v182-',dir=out.parent));files=[]
    try:
        for i,r in enumerate(p['selected'],1):
            for mode,img in variants(im.crop(r['source_rect'])).items():
                name=f'R{i:03d}_{mode}.png';img.save(tmp/name)
                files.append(dict(file=name,region=r['id'],mode=mode,size=list(img.size),sha256=digest((tmp/name).read_bytes())))
        b=dict(schema='jarvis-label-enhancement-v182',plan=p,files=files,native_ocr_executed=False,**FLAGS)
        (tmp/'bundle.json').write_bytes(encoded(b));(tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(f.read_bytes())}  {f.name}\n' for f in sorted(tmp.iterdir())),encoding='utf-8')
        if out.exists() or out.is_symlink():raise FileExistsError(out)
        tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return b


def verify(blob,report,folder):
    folder=Path(folder)
    if folder.is_symlink():raise ValueError('Symlink')
    raw=read_input(folder/'bundle.json');b=json.loads(raw)
    if b.get('schema')!='jarvis-label-enhancement-v182' or b.get('native_ocr_executed') is not False or any(b.get(k) is not False for k in FLAGS):raise ValueError('Invalid bundle')
    if b['plan']!=plan(blob,report,b['plan']['limit']):raise ValueError('Changed plan')
    expected=[(f'R{i:03d}_{mode}.png',r['id'],mode) for i,r in enumerate(b['plan']['selected'],1) for mode in MODES]
    if [(f['file'],f['region'],f['mode']) for f in b['files']]!=expected:raise ValueError('Wrong file membership')
    # Recompute expected pixels from the verified original, not only the mutable hashes.
    im=load(blob,report);expected_pixels={r['id']:variants(im.crop(r['source_rect'])) for r in b['plan']['selected']}
    manifest={'bundle.json':digest(raw)}
    for f in b['files']:
        data=read_input(folder/f['file'])
        if digest(data)!=f['sha256']:raise ValueError('Changed image')
        with Image.open(io.BytesIO(data)) as im:
            if im.format!='PNG' or list(im.size)!=f['size'] or getattr(im,'n_frames',1)!=1:raise ValueError('Invalid crop')
            want=expected_pixels[f['region']][f['mode']]
            if im.mode!=want.mode or im.size!=want.size or im.tobytes()!=want.tobytes():raise ValueError('Crop pixels differ from source transform')
        manifest[f['file']]=f['sha256']
    lines=read_input(folder/'MANIFEST.sha256').decode().splitlines();expected_lines={f'{h}  {n}' for n,h in manifest.items()}
    if len(lines)!=len(expected_lines) or set(lines)!=expected_lines or {f.name for f in folder.iterdir()}!=set(manifest)|{'MANIFEST.sha256'}:raise ValueError('Changed manifest')
    return b
