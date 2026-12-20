"""Verify V113 crops and import OCR with inverse rotation; no automatic promotion."""
import json,platform,subprocess
from pathlib import Path
from PIL import Image
from .targeted_capture_v113 import plan,source_box
from .vision_capture_v53 import atomic_new,parse
from .vision_geometry_v52 import normalize
from .workflow import digest,read_input
from .transfer import encoded
from .evidence import FLAGS,validate_observations


def verify(scan,report,folder):
    folder=Path(folder)
    if folder.is_symlink():raise ValueError('Symlink crop folder')
    raw=read_input(folder/'plan.json');p=json.loads(raw);base=plan(scan,report,p['limit'])
    if any(p.get(k)!=v for k,v in base.items()):raise ValueError('Plan mismatch')
    expected=[(f"{r['id']}_{rot}.png",r['id'],rot) for r in p['regions'] for rot in r['rotations']]
    if [(f['file'],f['region'],f['rotation_ccw']) for f in p['files']]!=expected:raise ValueError('Crop membership mismatch')
    manifest={'plan.json':digest(raw)}
    for f in p['files']:
        q=folder/f['file'];h=digest(read_input(q))
        if h!=f['sha256']:raise ValueError('Crop hash mismatch')
        with Image.open(q) as im:
            if list(im.size)!=f['size'] or im.format!='PNG' or getattr(im,'n_frames',1)!=1:raise ValueError('Wrong crop image')
        manifest[f['file']]=h
    lines=read_input(folder/'MANIFEST.sha256').decode().splitlines();expected={f'{h}  {n}' for n,h in manifest.items()}
    if len(lines)!=len(expected) or set(lines)!=expected or {f.name for f in folder.iterdir()}!=set(manifest)|{'MANIFEST.sha256'}:raise ValueError('Manifest mismatch')
    return p


def collect(scan,report,folder,out,swift=None,runner=None):
    p=verify(scan,report,folder);folder=Path(folder).resolve();out=Path(out);native=runner is None
    if native:
        expected=(Path(__file__).resolve().parents[2]/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift').resolve()
        if platform.system()!='Darwin' or swift is None or Path(swift).resolve()!=expected:raise ValueError('Bundled macOS Vision required')
        runner=lambda paths:subprocess.run(['/usr/bin/swift',str(expected),*paths],capture_output=True,check=True,timeout=240).stdout
    ident=dict(schema='jarvis-targeted-journal-v115',scan_sha256=digest(encoded(scan)),plan_sha256=digest(encoded(p)),engine='apple_vision' if native else 'fixture',swift_sha256=digest(read_input(swift)) if native else None)
    if out.is_symlink():raise ValueError('Symlink journal')
    out.mkdir(parents=True,exist_ok=True);meta=out/'session.json'
    if meta.exists():
        if json.loads(read_input(meta))!=ident:raise ValueError('Journal mismatch')
    else:atomic_new(meta,encoded(ident))
    rows=[];batches=[]
    for i in range(0,len(p['files']),10):
        names=[f['file'] for f in p['files'][i:i+10]];q=out/f'batch_{i:04d}.json';c=q.with_suffix('.sha256')
        if q.exists():
            raw=read_input(q)
            if read_input(c).decode()!=digest(raw):raise ValueError('Batch checksum mismatch')
        else:
            if c.exists():raise ValueError('Orphan checksum')
            raw=runner([str(folder/n) for n in names]);atomic_new(q,raw);atomic_new(c,digest(raw).encode())
        result=parse(raw,names);rows+=result;batches.append(dict(file=q.name,sha256=digest(raw),count=len(result)))
    return dict(identity=ident,batches=batches,results=rows)


def import_results(scan,p,rows,engine):
    validate_observations(scan)
    if engine not in ('apple_vision','fixture','tesseract') or p['source_sha256']!=scan['source_sha256'] or (p['width'],p['height'])!=(scan['width'],scan['height']):raise ValueError('Invalid import identity')
    files={f['file']:f for f in p['files']};regions={r['id']:r for r in p['regions']};parse(encoded(rows),list(files));accepted=[];rejected=[];errors=[];clipped=0
    for row in rows:
        name=row['file'];f=files[name];lines=row.get('lines')
        if not isinstance(lines,list) or len(lines)>200:raise ValueError('Bad lines')
        if row.get('error'):
            if lines:raise ValueError('Error with lines')
            errors.append(dict(file=name,error=str(row['error'])[:500]));continue
        for i,o in enumerate(lines):
            if not isinstance(o,dict):raise ValueError('Bad observation')
            fixed,reason=normalize(o.get('box'));text=o.get('text');conf=o.get('confidence')
            if fixed is None or not isinstance(text,str) or not text.strip() or len(text)>1000 or type(conf) not in (int,float) or not 0<=conf<=1:
                rejected.append(dict(file=name,index=i,reason=reason if fixed is None else 'invalid_observation'));continue
            b=source_box(regions[f['region']]['rect'],f['rotation_ccw'],fixed,p['width'],p['height']);clipped+=reason=='clipped'
            accepted.append(dict(text=text,confidence=conf,box=b,tile=f'targeted:{engine}:{name}',file=name,region=f['region'],index=i,rotation_ccw=f['rotation_ccw']))
    return dict(schema='jarvis-targeted-import-v115',engine=engine,source_sha256=scan['source_sha256'],scan_sha256=digest(encoded(scan)),plan_sha256=digest(encoded(p)),results_sha256=digest(encoded(rows)),accepted=accepted,rejected=rejected,errors=errors,clipped=clipped,automatic_promotion=False,native_ocr_verified_locally=False,**FLAGS)
