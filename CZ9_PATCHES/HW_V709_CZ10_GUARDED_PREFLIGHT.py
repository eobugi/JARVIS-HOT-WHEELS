#!/usr/bin/env python3
"""Guarded existing R7 preflight. M4 only; check is read-only.
Probe/regression require a local isolated venv and a functioning macOS
sandbox-exec policy. No install, Git write, new pilot, or production access.
Self-tests are Linux fixture tests, not physical macOS attestations.
"""
import argparse
import base64
import errno
import hashlib
import json
import os
import platform
import re
import signal
import stat
import subprocess
import sys
import time
import types
import uuid
from pathlib import Path

PROJECT = 'hot-wheels'
BASE_HEAD = 'bc3a90b6d4c3a5b70112b4e62a2b0065905fa6fd'
PILOT = 'PILOT_CZ9_V709_GUARDED_R7'
PRE = 'HW_V709_CZ9_PREFLIGHT.py'
GUARD_SHA = '8223d8803ec731b9acdc5b7fb7eebeada648234c280cd979b7fa5336eb92d5c8'
PRE_SHA = '76d9247a1f86c38db09c502b5e2c41a965309284579a5fbb0c9bf19a8d6778fc'
SANDBOX = '/usr/bin/sandbox-exec'
BUDGET = 256 * 1024**2
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
class Refusal(Exception): pass
def need(ok, msg):
    if not ok: raise Refusal(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()

def dirfd(path):
    path = Path(path)
    need(path.is_absolute() and '..' not in path.parts, 'Unsafe directory')
    fd = os.open('/', DIR)
    try:
        for part in path.parts[1:]:
            child = os.open(part, DIR, dir_fd=fd)
            os.close(fd); fd = child
        return fd
    except BaseException:
        os.close(fd); raise

def pinned(path, expected):
    path = Path(path)
    fd = dirfd(path.parent)
    try:
        with os.fdopen(os.open(path.name, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK, dir_fd=fd),'rb') as f:
            s = os.fstat(f.fileno())
            need(stat.S_ISREG(s.st_mode) and s.st_size <= 1000000, 'Invalid pinned file')
            raw = f.read(1000001)
        need(len(raw)==s.st_size and sha(raw)==expected, 'Tool SHA256 mismatch: '+path.name)
        return raw
    finally: os.close(fd)

def module(raw, path):
    m = types.ModuleType('_guarded_preflight_dependency')
    m.__file__ = str(path)
    exec(compile(raw,str(path),'exec'),m.__dict__)
    return m

def git(repo,*args):
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0',GIT_ALLOW_PROTOCOL='file')
    return subprocess.check_output(['git','-C',str(repo),*args],env=env,timeout=30)

def gates(g,head,anchor=BASE_HEAD):
    g.physical(); need(g.device=='M4','M4 only'); g.require_ssd()
    need(re.fullmatch(r'[0-9a-f]{40}',head) is not None,'Explicit valid HEAD required')
    local,ssd,name=g.roots(PROJECT)
    repo=local/name; patches=repo/'CZ9_PATCHES'
    g.code_path(patches/PRE,PROJECT,head)
    need(git(repo,'symbolic-ref','HEAD').strip()==b'refs/heads/main','Wrong branch')
    need(git(repo,'merge-base',anchor,head).decode().strip()==anchor,'HEAD is not descendant of accepted base')
    root=g.data_root(PROJECT); pilot=g.destination(root/PILOT,PROJECT,'data',head)
    fd=dirfd(pilot)
    try:
        s=os.fstat(fd)
        need(s.st_dev==g.mount.stat().st_dev,'Pilot outside SSD')
        identity=(s.st_dev,s.st_ino)
    finally: os.close(fd)
    g.space(pilot,0)
    return patches,root,pilot,identity

def inspect(g,head,anchor=BASE_HEAD):
    patches,root,pilot,identity=gates(g,head,anchor)
    p=g.source(patches/PRE,PROJECT)
    raw=pinned(p,PRE_SHA); pre=module(raw,p)
    receipt=pilot/pre.MARKER
    g.source(receipt,PROJECT)
    with receipt.open('rb') as f: marker=f.read(4097)
    need(len(marker)<=4096 and marker.startswith(pre.MARKER_PREFIX+b'JOANNA GUARD CZ10; R7 verified; no OCR or regression yet.\nV304: '),'Invalid guarded assembly receipt')
    result=pre.inspect(pilot,patches)
    need(result['all_applied'] and result['baseline_files']==764 and result['baseline_groups']==14,'R7 not completely verified')
    need(gates(g,head,anchor)==(patches,root,pilot,identity),'Pilot or Git changed during inspection')
    return dict(preflight=result,test_plan=pre.test_plan(pilot),receipt_sha256=sha(marker),head=head,
                pilot=str(pilot),identity=identity),raw

def make_scratch(g,head,anchor=BASE_HEAD):
    _,root,pilot,_=gates(g,head,anchor)
    name='PREFLIGHT_CZ10_'+uuid.uuid4().hex
    target=g.destination(root/name,PROJECT,'data',head)
    g.space(target,BUDGET)
    fd=dirfd(root)
    try:
        g.require_ssd()
        need(os.fstat(fd).st_dev==g.mount.stat().st_dev,'Scratch outside SSD')
        os.mkdir(name,0o700,dir_fd=fd)
        child=os.open(name,DIR,dir_fd=fd)
        try:
            s=os.fstat(child)
            need(s.st_dev==g.mount.stat().st_dev,'Scratch device changed')
        finally: os.close(child)
    finally: os.close(fd)
    return target,(s.st_dev,s.st_ino)

def live(g,target,identity):
    g.require_ssd()
    fd=dirfd(target)
    try:
        s=os.fstat(fd)
        need((s.st_dev,s.st_ino)==identity and s.st_dev==g.mount.stat().st_dev,'Scratch moved or replaced')
    finally: os.close(fd)
    g.space(target/'reserve_probe',BUDGET)

def sandbox_profile(target):
    literal=json.dumps(str(target),ensure_ascii=False)
    return '(version 1) (allow default) (deny file-write*) (allow file-write* (subpath '+literal+') (literal "/dev/null")) (deny network*)'

def child_env(target):
    return {'HOME':str(target),'TMPDIR':str(target),'TMP':str(target),'TEMP':str(target),
            'XDG_CACHE_HOME':str(target),'XDG_CONFIG_HOME':str(target),'XDG_DATA_HOME':str(target),
            'PATH':'/opt/homebrew/bin:/opt/local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',
            'PYTHONDONTWRITEBYTECODE':'1','LANG':'en_US.UTF-8'}

# Smoke test opens the existing marker without truncation or writing; failure
# to deny that open is a refusal. Bind loopback only, no outbound connection.
SMOKE = r"""
import os,sys,socket,errno
from pathlib import Path
scratch,marker=map(Path,sys.argv[1:])
def blocked(fn):
    try: result=fn()
    except OSError as e:
        if e.errno in (errno.EPERM,errno.EACCES): return
        raise
    else:
        if isinstance(result,int): os.close(result)
        raise RuntimeError('Sandbox did not deny restricted operation')
with (scratch/'sandbox_smoke.txt').open('x') as f: f.write('scratch write PASS')
blocked(lambda:os.open(marker,os.O_WRONLY|os.O_NOFOLLOW))
def bind():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s: s.bind(('127.0.0.1',0))
blocked(bind)
print('SANDBOX_SMOKE PASS',flush=True)
"""
CHILD = r"""
import base64,hashlib,sys
raw=base64.b64decode(sys.argv[1],validate=True)
if hashlib.sha256(raw).hexdigest()!=sys.argv[2]: raise RuntimeError('preflight bytes mismatch')
d={'__name__':'_guarded_original','__file__':sys.argv[3]}
exec(compile(raw,sys.argv[3],'exec'),d)
sys.exit(d['main'](sys.argv[4:]))
"""

def sandbox_run(g,target,identity,args,timeout):
    live(g,target,identity)
    cmd=[SANDBOX,'-p',sandbox_profile(target),sys.executable,'-I','-B',*args]
    p=subprocess.Popen(cmd,cwd=target,env=child_env(target),start_new_session=True)
    deadline=time.monotonic()+timeout
    try:
        while True:
            live(g,target,identity)
            try: rc=p.wait(timeout=1); break
            except subprocess.TimeoutExpired:
                need(time.monotonic()<deadline,'Sandbox child timed out')
        live(g,target,identity)
        return rc
    except BaseException:
        if p.poll() is None:
            try: os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError: pass
        p.wait()
        raise

def require_venv(g):
    need(sys.prefix!=sys.base_prefix,'Use explicit existing isolated venv Python')
    local,_,_=g.roots(PROJECT); prefix=Path(sys.prefix).absolute()
    need(local in prefix.parents or g.data_root(PROJECT) in prefix.parents,'Venv outside approved project')
    need(not any(x.startswith('PILOT_CZ9_V709_') or x=='REPO_HOT_WHEELS_PARTIAL' for x in prefix.parts),'Venv in pilot or Git prohibited')
    fd=dirfd(prefix);os.close(fd)
    need(platform.system()=='Darwin' and platform.machine()=='arm64' and os.access(SANDBOX,os.X_OK),'macOS sandbox unavailable; no execution')

def run(g,head,mode,anchor=BASE_HEAD):
    before,raw=inspect(g,head,anchor)
    print(json.dumps(dict(status='guarded_preflight_verified',mode=mode,**before),indent=2),flush=True)
    if mode=='check':
        return 0
    need(mode in ('probe','regression'),'Unsupported mode')
    require_venv(g)
    target,identity=make_scratch(g,head,anchor)
    print('SSD scratch:',target,flush=True)
    patches,_,pilot,_=gates(g,head,anchor)
    try:
        need(sandbox_run(g,target,identity,['-c',SMOKE,str(target),str(pilot/'ASSEMBLY_PASS.txt')],30)==0,'Sandbox smoke failed; tests blocked')
        result=sandbox_run(g,target,identity,['-c',CHILD,base64.b64encode(raw).decode(),PRE_SHA,str(patches/PRE),
                        '--pilot',str(pilot),'--patches',str(patches),'--'+mode],960 if mode=='regression' else 120)
    finally:
        after,_=inspect(g,head,anchor)
        need(before==after,'Pilot, receipt or Git changed during execution')
    status=('guarded_'+mode+'_passed') if result==0 else ('dependencies_missing' if result==4 else 'guarded_'+mode+'_failed')
    print(json.dumps(dict(status=status,exit_code=result,head=head,pilot_unchanged=True,write_policy="SSD_scratch_only",sandbox_smoke_passed=True,
                          native_vision_tested=False,field_accuracy_measured=False,
                          full_regression_tested=bool(mode=='regression' and result==0),scratch=str(target)),indent=2),flush=True)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    for n in ('check','probe','regression'): mode.add_argument('--'+n,action='store_true')
    p.add_argument('--expected-head',default=BASE_HEAD)
    a=p.parse_args()
    try:
        need(sys.flags.isolated and sys.dont_write_bytecode,'Use python -I -B')
        need(platform.system()=='Darwin' and platform.machine()=='arm64','M4 macOS only')
        path=Path('/Volumes/Extreme SSD/JOANNA/ARCHIWA WSPÓLNE/NARZEDZIA/JOANNA_GUARD.py')
        gm=module(pinned(path,GUARD_SHA),path)
        return run(gm.Guard(),a.expected_head,'check' if a.check else 'probe' if a.probe else 'regression')
    except Exception as e:
        print('STOP:',type(e).__name__,str(e),file=sys.stderr,flush=True)
        return 2

if __name__=='__main__': sys.exit(main())
