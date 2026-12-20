"""Publish a verified JSON envelope atomically without replacing existing files."""
import json,os,tempfile
from pathlib import Path
from .evaluation_v668 import verify


def save(envelope,destination):
    if not verify(envelope): raise ValueError('invalid report checksum')
    path=Path(destination)
    if path.suffix.lower()!='.json': raise ValueError('JSON destination required')
    raw=(json.dumps(envelope,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf-8')
    if len(raw)>20_000_000: raise ValueError('report byte limit')
    fd,temp=tempfile.mkstemp(prefix='.jarvis-report-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.link(temp,path)  # Atomic no-clobber publication in the same directory.
    finally: os.unlink(temp)
    return path
