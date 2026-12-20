"""Append-only-by-name private report snapshots; no overwrite, no raw paste."""
import os
import stat
import tempfile
from pathlib import Path
from .smoke_report_v235 import parse
from .smoke_review_v237 import review,canonical


def archive(raw,expected_manifest,expected_count,directory):
    r = parse(raw)
    result = review(raw,expected_manifest,expected_count)
    if result['release_identity']!='matched':
        raise ValueError('Report not bound to expected release')
    directory = Path(directory)
    # Caller supplies a dedicated, existing, owner-only directory outside release.
    root = Path(__file__).resolve().parents[2]
    if directory.is_symlink() or not directory.is_dir() or directory.resolve().is_relative_to(root):
        raise ValueError('Unsafe archive directory')
    s = directory.stat()
    if s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode)!=0o700:
        raise ValueError('Archive must be private')
    path = directory / (result['report_sha256']+'.json')
    payload = canonical({'report':r,'review':result})+b'\n'
    fd,tmp = tempfile.mkstemp(prefix='.pending-',dir=directory)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(payload);f.flush();os.fsync(f.fileno())
        try:
            os.link(tmp,path)
        except FileExistsError:
            # Refuse symlinks, non-regular objects and any conflicting existing data.
            if path.is_symlink() or not path.is_file() or path.stat().st_size!=len(payload) or path.stat().st_uid!=os.getuid() or stat.S_IMODE(path.stat().st_mode)!=0o600 or path.read_bytes()!=payload:
                raise ValueError('Archive conflict') from None
            return 'already_saved'
        dfd = os.open(directory,os.O_RDONLY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
        return 'saved'
    finally:
        os.unlink(tmp)
