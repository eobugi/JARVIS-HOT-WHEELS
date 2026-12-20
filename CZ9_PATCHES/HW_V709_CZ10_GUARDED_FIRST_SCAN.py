#!/usr/bin/env python3
"""M4 diagnostic Apple-only FIRST_SCAN in JOANNA GUARD scratch.
No production, installation, reference acquisition or accuracy attestation.
"""
import argparse
import base64
import hashlib
import json
import os
import platform
import re
import stat
import sys
import types
from pathlib import Path

PROJECT='hot-wheels'
HEAD='4e66b921bd74ce956272324670dcfd1489dc82e0'
GUARD_SHA='8223d8803ec731b9acdc5b7fb7eebeada648234c280cd979b7fa5336eb92d5c8'
OCR_SHA='cdfd63d31aecfde6b421ecd8c246909e0a31f5aeb9de6b80bfd695cd7086fe89'
BASE_SHA='8632b09dc90d8a352441dd1db0ebf7b8a893c51efa54caad1e1c937e50241f4a'
FIRST='HW_V709_CZ9_FIRST_SCAN.py'
FIRST_SHA='b2280608d2e7e31b72df8ffd6db7fa420814b9633696c7208f0be873a08f4a5c'
VISION_SCRATCH='PREFLIGHT_CZ10_4dd616b3054a415698d43efefd74aa8e'
VISION_SHA='936ff05aec35b76a76efba97302dc3347e823c19d81faf19e71a75a7d54120b2'
SWIFT='JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift'
SWIFT_SHA='ccf587e16e64d5291c90f4fe5e67ef0e80dcd43f44b5e9ea0da59a85cd2ab8e9'
MAX_PHOTO=30_000_000
class Refusal(Exception): pass
def need(ok,msg):
    if not ok: raise Refusal(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()

def read_regular(path,limit):
    p=Path(path)
    need(p.is_absolute() and '..' not in p.parts,'Absolute safe path required')
    fd=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for component in p.parts[1:-1]:
            child=os.open(component,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=child
        with os.fdopen(os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
            s=os.fstat(f.fileno())
            need(stat.S_ISREG(s.st_mode) and 0<s.st_size<=limit,'Not a supported regular file')
            raw=f.read(limit+1)
            need(len(raw)==s.st_size,'Input changed while reading')
            return raw
    finally: os.close(fd)

def load(path,digest):
    raw=read_regular(path,1_000_000)
    need(sha(raw)==digest,'Pinned code SHA mismatch: '+str(path))
    m=types.ModuleType('_guarded_scan_dependency');m.__file__=str(path)
    exec(compile(raw,str(path),'exec'),m.__dict__)
    return m

def vision_gate(root):
    d=root/VISION_SCRATCH
    raw=read_regular(d/'vision_native.json',30_000_000)
    receipt=json.loads(read_regular(d/'VISION_SMOKE_RECEIPT.json',100_000))
    need(sha(raw)==VISION_SHA and receipt==dict(status='native_vision_smoke_passed',
        synthetic_text='HOT WHEELS 123',development_photo_lines=36,raw_sha256=VISION_SHA,
        field_accuracy_measured=False),'Prior native Vision evidence mismatch')
    return sha(raw)

def photo_input(g,photo,expected):
    need(re.fullmatch('[a-f0-9]{64}',expected) is not None,'Explicit photo SHA256 required')
    p=g.source(photo,PROJECT)
    need(p.suffix.lower() in ('.jpg','.jpeg','.png','.webp','.heic','.heif'),'Unsupported photo extension')
    need(not any(x.startswith(('PILOT_CZ9_','PREFLIGHT_CZ10_','PIERWSZE_ROZPOZNANIE_')) for x in p.parts),
         'Select a new independent photo, not existing pilot or session evidence')
    raw=read_regular(p,MAX_PHOTO)
    need(sha(raw)==expected,'Photo SHA mismatch')
    return p,raw

def child_main(raw,expected,first,pilot,patches,target,photo,photo_sha):
    import subprocess,tempfile
    need(sha(raw)==expected,'FIRST_SCAN bytes mismatch')
    need(sha(read_regular(photo,MAX_PHOTO))==photo_sha,'Frozen photo mismatch')
    m=types.ModuleType('_first_scan');m.__file__=str(first)
    exec(compile(raw,str(first),'exec'),m.__dict__)
    cache=target/'swift_cache';cache.mkdir()
    original_temp=tempfile.mkdtemp
    original_run=subprocess.run
    sessions=[]
    def scoped_session(*args,**kw):
        need(not args and set(kw)=={'prefix','dir'} and
             kw['prefix']=='PIERWSZE_ROZPOZNANIE_V709_' and Path(kw['dir'])==pilot.parent and not sessions,
             'Unexpected FIRST_SCAN session allocation')
        result=original_temp(prefix=kw['prefix'],dir=target)
        sessions.append(Path(result))
        return result
    def scoped_run(args,*a,**kw):
        if isinstance(args,(list,tuple)) and args and str(args[0])=='/usr/bin/swift':
            need(len(args)>=2 and Path(args[1])==pilot/SWIFT,'Unexpected Swift program')
            args=[args[0],'-module-cache-path',str(cache),*args[1:]]
        return original_run(args,*a,**kw)
    m.tempfile=types.SimpleNamespace(mkdtemp=scoped_session)
    subprocess.run=scoped_run
    try:
        summary=m.scan(pilot,patches,patches/'HW_V709_CZ9_PREFLIGHT.py',photo)
    finally:
        subprocess.run=original_run
    need(len(sessions)==1,'No unique scan session')
    return validate_summary(summary,sessions[0],photo_sha)

def validate_summary(summary,session,photo_sha):
    need(isinstance(summary,dict) and summary.get('source_photo_sha256')==photo_sha and
         summary.get('native_runner_completed') is True and summary.get('new_native_ocr') is True,
         'Incomplete or inconsistent scan output')
    need(all(summary.get(k) is False for k in ('field_accuracy_measured','physical_count_confirmed',
        'variant_confirmed','pricing_approved','visual_reference_ranking')),'Unexpected acceptance or accuracy flag')
    panel=session/'review.html'
    need(summary.get('panel')==str(panel),'Unexpected panel location')
    need(json.loads(read_regular(session/'complete.json',1_000_000))==summary,'Summary readback mismatch')
    digest=sha(read_regular(panel,30_000_000))
    return dict(status='first_scan_child_completed',session=str(session),panel=str(panel),
                panel_sha256=digest,summary=summary)

CHILD=r"""
import base64,sys
from pathlib import Path
wrapper=base64.b64decode(sys.argv[1],validate=True)
import hashlib
if hashlib.sha256(wrapper).hexdigest()!=sys.argv[2]:raise RuntimeError('Wrapper mismatch')
d={'__name__':'_guarded_scan_child'}
exec(compile(wrapper,'guarded_first_scan','exec'),d)
raw=base64.b64decode(sys.argv[3],validate=True)
r=d['child_main'](raw,sys.argv[4],*map(Path,sys.argv[5:10]),sys.argv[10])
target=Path(sys.argv[8])
import json
with (target/'FIRST_SCAN_CHILD.json').open('x') as f:json.dump(r,f,indent=2)
print(json.dumps(r,indent=2),flush=True)
"""

def run(base,o,g,head,photo,photo_sha,ocr_receipt,wrapper):
    before,_=base.inspect(g,head,anchor=HEAD)
    ocr=o.validate_ocr(g,ocr_receipt)
    base.require_venv(g)
    need(Path(sys.prefix)==g.data_root(PROJECT)/'DEPENDENCIES_CZ10_V709/venv','Accepted SSD venv required')
    patches,root,pilot,_=base.gates(g,head,anchor=HEAD)
    vision_gate(root)
    base.pinned(g.source(pilot/SWIFT,PROJECT),SWIFT_SHA)
    first=g.source(patches/FIRST,PROJECT)
    raw=base.pinned(first,FIRST_SHA)
    original,photo_raw=photo_input(g,photo,photo_sha)
    target,identity=base.make_scratch(g,head,anchor=HEAD)
    print('SSD scratch:',target,flush=True)
    frozen=g.destination(target/('input'+original.suffix.lower()),PROJECT,'data',head)
    g.space(frozen,len(photo_raw)+base.BUDGET)
    base.live(g,target,identity)
    g.write(frozen,[photo_raw],photo_sha)
    need(sha(read_regular(frozen,MAX_PHOTO))==photo_sha,'Frozen photo readback mismatch')
    try:
        need(base.sandbox_run(g,target,identity,['-c',base.SMOKE,str(target),str(pilot/'ASSEMBLY_PASS.txt')],30)==0,'Sandbox failed')
        args=['-c',CHILD,base64.b64encode(wrapper).decode(),sha(wrapper),
              base64.b64encode(raw).decode(),FIRST_SHA,str(first),str(pilot),str(patches),str(target),str(frozen),photo_sha]
        rc=base.sandbox_run(g,target,identity,args,1800)
    finally:
        after,_=base.inspect(g,head,anchor=HEAD)
        need(before==after,'Pilot or Git changed')
        need(o.validate_ocr(g,ocr_receipt)==ocr,'OCR changed')
        need(vision_gate(root)==VISION_SHA,'Native evidence changed')
        base.pinned(first,FIRST_SHA)
        base.pinned(pilot/SWIFT,SWIFT_SHA)
        need(sha(read_regular(original,MAX_PHOTO))==photo_sha,'Original photo changed')
    need(rc==0,'FIRST_SCAN failed; preserve scratch')
    result=json.loads(read_regular(target/'FIRST_SCAN_CHILD.json',1_000_000))
    session=Path(result['session'])
    need(session.parent==target and session.name.startswith('PIERWSZE_ROZPOZNANIE_V709_'),'Unexpected session')
    need(validate_summary(result['summary'],session,photo_sha)==result,'Child receipt mismatch')
    base.live(g,target,identity)
    report=dict(status='guarded_first_scan_completed',head=head,pilot_unchanged=True,
                production_modified=False,field_accuracy_measured=False,reference_bank_new=False,
                photo_sha256=photo_sha,vision_smoke_previously_passed=True,
                scratch=str(target),**{k:result[k] for k in ('session','panel','panel_sha256','summary')})
    receipt=g.destination(target/'GUARDED_FIRST_SCAN_RECEIPT.json',PROJECT,'data',head)
    data=json.dumps(report,indent=2).encode()
    g.write(receipt,[data],sha(data))
    print(json.dumps(report,indent=2),flush=True)
    return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-head',required=True)
    parser.add_argument('--ocr-receipt-sha256',required=True)
    parser.add_argument('--photo',required=True,type=Path)
    parser.add_argument('--photo-sha256',required=True)
    a=parser.parse_args()
    try:
        need(sys.flags.isolated and sys.dont_write_bytecode,'Use python -I -B')
        need(platform.system()=='Darwin' and platform.machine()=='arm64','M4 macOS only')
        g=load(Path('/Volumes/Extreme SSD/JOANNA/ARCHIWA WSPÓLNE/NARZEDZIA/JOANNA_GUARD.py'),GUARD_SHA).Guard()
        g.physical();need(g.device=='M4','M4 only');g.require_ssd()
        local,_,repo=g.roots(PROJECT)
        patches=local/repo/'CZ9_PATCHES'
        own=patches/Path(__file__).name
        g.code_path(own,PROJECT,a.expected_head)
        need(Path(__file__)==own,'Run committed wrapper from repository')
        base=load(patches/'HW_V709_CZ10_GUARDED_PREFLIGHT.py',BASE_SHA)
        o=load(patches/'HW_V709_CZ10_OCR_PREFLIGHT.py',OCR_SHA)
        return run(base,o,g,a.expected_head,a.photo,a.photo_sha256,a.ocr_receipt_sha256,read_regular(own,1_000_000))
    except Exception as e:
        print('STOP:',type(e).__name__,str(e),file=sys.stderr,flush=True);return 2

if __name__=='__main__':sys.exit(main())
