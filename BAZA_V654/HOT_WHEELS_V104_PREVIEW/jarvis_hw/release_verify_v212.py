"""Read-only full release verification, not source authentication."""
import hashlib,re,stat,os
from pathlib import Path

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def verify(root,expected_manifest=None):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError('Unsafe root')
    m=root/'MANIFEST.sha256'
    if m.is_symlink() or not m.is_file() or m.stat().st_size>8*1024*1024:raise ValueError('Unsafe manifest')
    raw=m.read_bytes();anchor=hashlib.sha256(raw).hexdigest()
    if expected_manifest is not None and anchor!=expected_manifest:raise ValueError('Manifest anchor mismatch')
    entries={}
    for line in raw.decode('utf8').splitlines():
        h,n=line.split('  ',1)
        if not re.fullmatch('[a-f0-9]{64}',h) or n in entries or n=='MANIFEST.sha256' or '\\' in n or any(x in ('','.','..') for x in n.split('/')):raise ValueError('Invalid manifest')
        entries[n]=h
    if not entries:raise ValueError('Empty manifest')
    actual=set();unsafe=[]
    for parent,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            p=Path(parent)/name;n=p.relative_to(root).as_posix()
            if p.is_symlink() or not (p.is_dir() or stat.S_ISREG(p.stat().st_mode)):unsafe.append(n)
            elif p.is_file() and n!='MANIFEST.sha256':actual.add(n)
    bad=sorted(n for n in actual&entries.keys() if digest(root/n)!=entries[n]);missing=sorted(entries.keys()-actual);extra=sorted(actual-entries.keys())
    return dict(manifest_sha256=anchor,expected=len(entries),matched=len(entries)-len(bad)-len(missing),missing=missing,extra=extra,unsafe=sorted(unsafe),mismatched=bad,complete=not(bad or missing or extra or unsafe),source_authenticated=False,network_used=False)
