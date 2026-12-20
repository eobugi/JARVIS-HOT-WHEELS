#!/usr/bin/env python3
"""Bind a received SSD OCR installation to the existing guarded R8 preflight.
M4 only; no installation, global PATH changes, pilot writes or Git writes.
The installer receipt hash must be supplied from its physical result.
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

BASE_HEAD = 'bc3a90b6d4c3a5b70112b4e62a2b0065905fa6fd'
BASE_NAME = 'HW_V709_CZ10_GUARDED_PREFLIGHT.py'
BASE_SHA = '8632b09dc90d8a352441dd1db0ebf7b8a893c51efa54caad1e1c937e50241f4a'
GUARD_SHA = '8223d8803ec731b9acdc5b7fb7eebeada648234c280cd979b7fa5336eb92d5c8'
PROJECT = 'hot-wheels'
MAX_RECEIPT = 4*1024**2
MAX_BINARY = 128*1024**2
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
class Refusal(Exception): pass
def need(ok,msg):
    if not ok: raise Refusal(msg)

def directory(path):
    p=Path(path)
    need(p.is_absolute() and '..' not in p.parts,'Unsafe directory')
    fd=os.open('/',DIR)
    try:
        for part in p.parts[1:]:
            q=os.open(part,DIR,dir_fd=fd);os.close(fd);fd=q
        return fd
    except BaseException:
        os.close(fd);raise

def file_check(path,expected,limit,device=None,keep=False):
    need(isinstance(expected,str) and re.fullmatch('[0-9a-f]{64}',expected),'Expected SHA256 required')
    p=Path(path);fd=directory(p.parent)
    try:
        with os.fdopen(os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
            s=os.fstat(f.fileno())
            need(stat.S_ISREG(s.st_mode) and 0<s.st_size<=limit,'Not a bounded regular file: '+str(p))
            need(device is None or s.st_dev==device,'File outside SSD')
            h=hashlib.sha256();chunks=[];count=0
            while True:
                b=f.read(1024**2)
                if not b:break
                count+=len(b);need(count<=limit,'File grew')
                h.update(b)
                if keep:chunks.append(b)
            end=os.fstat(f.fileno())
            identity=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
            need(identity==(end.st_dev,end.st_ino,end.st_size,end.st_mtime_ns,end.st_ctime_ns)
                 and count==s.st_size and h.hexdigest()==expected,'SHA or file identity mismatch: '+str(p))
        return identity,b''.join(chunks) if keep else None
    finally:os.close(fd)

def load(path,digest):
    _,raw=file_check(path,digest,1024**2,keep=True)
    m=types.ModuleType('_pinned_ocr_dependency');m.__file__=str(path)
    exec(compile(raw,str(path),'exec'),m.__dict__)
    return m

def inside_resolved(path,prefix):
    p=Path(path)
    need(p.is_absolute() and '..' not in p.parts and prefix in p.parents,'OCR path outside expected prefix')
    r=p.resolve(strict=True)
    need(prefix in r.parents,'OCR symlink escapes prefix')
    return r

def validate_ocr(g,receipt_sha,anchor=BASE_HEAD):
    g.physical();need(g.device=='M4','M4 only');g.require_ssd()
    root=g.data_root(PROJECT)/'OCR_CZ10_V709'
    fd=directory(root)
    try:
        s=os.fstat(fd);device=s.st_dev
        need(device==g.mount.stat().st_dev,'OCR root outside SSD')
        root_id=(s.st_dev,s.st_ino)
    finally:os.close(fd)
    receipt=root/'OCR_RECEIPT.json'
    receipt_id,raw=file_check(receipt,receipt_sha,MAX_RECEIPT,device,True)
    d=json.loads(raw)
    need(isinstance(d,dict) and d.get('status')=='ocr_ssd_installed' and d.get('head')==anchor,
         'OCR receipt status or source HEAD mismatch')
    smoke=d.get('ocr_smoke')
    need(d.get('system_install') is False and isinstance(smoke,str)
         and ' '.join(smoke.upper().split())=='HOT WHEELS 123','OCR receipt not accepted')
    packets=d.get('packages')
    need(isinstance(packets,list) and all(isinstance(x,dict) for x in packets),'Missing package inventory')
    need(sum(x.get('name')=='tesseract' and x.get('version')=='5.5.4' for x in packets)==1
         and sum(x.get('name')=='tesseract' for x in packets)==1,'Unexpected OCR version')
    prefix=root/'tesseract_env'
    fd=directory(prefix)
    try:
        s=os.fstat(fd);need(s.st_dev==device,'OCR prefix outside SSD')
        prefix_id=(s.st_dev,s.st_ino)
    finally:os.close(fd)
    tess=prefix/'bin/tesseract'
    need(d.get('tesseract')==str(tess),'Unexpected Tesseract path')
    need(isinstance(d.get('tessdata_prefix'),str),'Missing data path')
    data=Path(d['tessdata_prefix'])
    eng=data/'eng.traineddata'
    tess_real=inside_resolved(tess,prefix)
    eng_real=inside_resolved(eng,prefix)
    need(os.access(tess,os.X_OK),'Tesseract not executable')
    files=[]
    for p,h in ((root/'micromamba',d.get('micromamba_sha256')),
                (tess_real,d.get('tesseract_sha256')),
                (eng_real,d.get('eng_sha256'))):
        ident,_=file_check(p,h,MAX_BINARY,device)
        files.append((str(p),h,ident))
    g.require_ssd()
    return dict(receipt_sha256=receipt_sha,receipt_identity=receipt_id,
                root_identity=root_id,prefix_identity=prefix_id,
                tesseract=str(tess),tessdata_prefix=str(data),files=files)

def scoped_env(base,scratch,ocr):
    env=base.child_env(scratch)
    env['PATH']=str(Path(ocr['tesseract']).parent)+':'+env['PATH']
    env['TESSDATA_PREFIX']=ocr['tessdata_prefix']
    env['OMP_THREAD_LIMIT']='1'
    return env

LOOKUP = r"""
import os,shutil,subprocess,sys
expected,data=sys.argv[1:]
if shutil.which('tesseract')!=expected or os.environ.get('TESSDATA_PREFIX')!=data:
    raise RuntimeError('Unexpected OCR path or data')
r=subprocess.run([expected,'--list-langs'],capture_output=True,text=True,timeout=30,check=True)
if 'eng' not in [line.strip() for line in r.stdout.splitlines()]: raise RuntimeError('English OCR unavailable')
print('OCR_SCOPED_LOOKUP PASS',flush=True)
"""

def run(base,g,head,mode,receipt_sha,anchor=BASE_HEAD):
    need(mode in ('probe','regression'),'Unsupported mode')
    before,raw=base.inspect(g,head,anchor)
    ocr=validate_ocr(g,receipt_sha,anchor)
    base.require_venv(g)
    need(Path(sys.prefix)==g.data_root(PROJECT)/'DEPENDENCIES_CZ10_V709/venv','Use accepted SSD venv')
    target,identity=base.make_scratch(g,head,anchor)
    patches,_,pilot,_=base.gates(g,head,anchor)
    print(json.dumps(dict(status='ocr_guarded_preflight_verified',mode=mode,**before,
                          ocr_receipt_sha256=receipt_sha,tesseract=ocr['tesseract']),indent=2),flush=True)
    print('SSD scratch:',target,flush=True)
    original_env=base.child_env
    local_env=scoped_env(base,target,ocr)
    def checked(args,timeout):
        need(validate_ocr(g,receipt_sha,anchor)==ocr,'OCR changed before child')
        rc=base.sandbox_run(g,target,identity,args,timeout)
        need(validate_ocr(g,receipt_sha,anchor)==ocr,'OCR changed after child')
        return rc
    try:
        base.child_env=lambda p:dict(local_env) if p==target else original_env(p)
        need(checked(['-c',base.SMOKE,str(target),str(pilot/'ASSEMBLY_PASS.txt')],30)==0,'Sandbox smoke failed')
        need(checked(['-c',LOOKUP,ocr['tesseract'],ocr['tessdata_prefix']],60)==0,'Scoped OCR check failed')
        result=checked(['-c',base.CHILD,base64.b64encode(raw).decode(),base.PRE_SHA,
                        str(patches/base.PRE),'--pilot',str(pilot),'--patches',str(patches),'--'+mode],
                       960 if mode=='regression' else 120)
    finally:
        base.child_env=original_env
        after,_=base.inspect(g,head,anchor)
        need(before==after,'Pilot, receipt or Git changed')
        need(validate_ocr(g,receipt_sha,anchor)==ocr,'OCR changed during execution')
    status=('guarded_ocr_'+mode+'_passed') if result==0 else ('dependencies_missing' if result==4 else 'guarded_ocr_'+mode+'_failed')
    print(json.dumps(dict(status=status,exit_code=result,head=head,pilot_unchanged=True,
                          ocr_receipt_sha256=receipt_sha,ocr_identity_unchanged=True,
                          scoped_ocr_lookup_passed=True,sandbox_smoke_passed=True,
                          write_policy='SSD_scratch_only',native_vision_tested=False,
                          field_accuracy_measured=False,full_regression_tested=bool(mode=='regression' and result==0),
                          scratch=str(target)),indent=2),flush=True)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--probe',action='store_true');mode.add_argument('--regression',action='store_true')
    parser.add_argument('--expected-head',required=True)
    parser.add_argument('--ocr-receipt-sha256',required=True)
    a=parser.parse_args()
    try:
        need(sys.flags.isolated and sys.dont_write_bytecode,'Use python -I -B')
        need(platform.system()=='Darwin' and platform.machine()=='arm64','M4 macOS only')
        guard=Path('/Volumes/Extreme SSD/JOANNA/ARCHIWA WSPÓLNE/NARZEDZIA/JOANNA_GUARD.py')
        g=load(guard,GUARD_SHA).Guard()
        g.physical();need(g.device=='M4','M4 only');g.require_ssd()
        local,_,repo=g.roots(PROJECT)
        path=local/repo/'CZ9_PATCHES'/BASE_NAME
        g.code_path(path,PROJECT,a.expected_head)
        base=load(path,BASE_SHA)
        return run(base,g,a.expected_head,'probe' if a.probe else 'regression',a.ocr_receipt_sha256)
    except Exception as e:
        print('STOP:',type(e).__name__,str(e),file=sys.stderr,flush=True)
        return 2
if __name__=='__main__':sys.exit(main())
