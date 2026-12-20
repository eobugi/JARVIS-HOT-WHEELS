"""Publish complete registry/intent bytes without replacing existing paths."""
import os
import tempfile
from pathlib import Path
from .transfer import encoded


def publish_new(path,data):
    p=Path(path)
    payload=encoded(data)+b'\n'
    fd,tmp=tempfile.mkstemp(prefix='.jarvis-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp,p)
        d=os.open(p.parent,os.O_RDONLY)
        try: os.fsync(d)
        finally: os.close(d)
    finally:
        os.unlink(tmp)
