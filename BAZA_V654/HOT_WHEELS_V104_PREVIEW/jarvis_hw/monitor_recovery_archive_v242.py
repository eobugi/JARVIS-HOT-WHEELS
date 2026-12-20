"""Archive a fresh sanitized recovery snapshot outside session and release, never raw captures."""
import os,tempfile
from pathlib import Path
from .monitor_config_v140 import private_dir,private_file
from .monitor_recovery_v240 import inspect
from .transfer import encoded

def archive(cfg,directory,destination,expected):
    src=private_dir(directory).resolve();dest=private_dir(destination).resolve()
    root=Path(__file__).resolve().parents[2]
    if dest.is_relative_to(src) or src.is_relative_to(dest) or dest.is_relative_to(root) or root.is_relative_to(dest):raise ValueError('Separate archive directory required')
    s=inspect(cfg,directory)
    if s['snapshot_sha256']!=expected:raise ValueError('Snapshot changed')
    path=dest/(expected+'.json');payload=encoded(s)+b'\n'
    fd,tmp=tempfile.mkstemp(prefix='.pending-',dir=dest)
    try:
        with os.fdopen(fd,'wb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
        try:os.link(tmp,path)
        except FileExistsError:
            if private_file(path).stat().st_size!=len(payload) or path.read_bytes()!=payload:raise ValueError('Archive conflict') from None
            return 'already_saved'
        finally:os.unlink(tmp)
        dfd=os.open(dest,os.O_RDONLY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
        return 'saved'
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
