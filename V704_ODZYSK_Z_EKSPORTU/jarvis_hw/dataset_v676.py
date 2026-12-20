"""Fingerprint the local Python source tree and record the actual runtime versions."""
import hashlib,json,platform,sys
from pathlib import Path
from PIL import __version__ as pillow_version


def fingerprint(root=None):
    root=Path(__file__).parent if root is None else Path(root)
    if not root.is_dir() or root.is_symlink(): raise ValueError('invalid source directory')
    files=[]; total=0
    for p in sorted(root.glob('*.py')):
        if p.is_symlink() or not p.is_file(): raise ValueError('invalid source file')
        with p.open('rb') as f: raw=f.read(2_000_001)
        total+=len(raw)
        if len(raw)>2_000_000 or total>20_000_000 or len(files)>=2000: raise ValueError('source inventory limit')
        files.append(dict(name=p.name,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)))
    if not files: raise ValueError('empty source inventory')
    digest=hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
    return dict(source_sha256=digest,source_files=len(files),files=files,python=platform.python_version(),pillow=pillow_version,system=platform.system(),machine=platform.machine(),implementation=sys.implementation.name,authenticated=False,scope='top-level jarvis_hw Python sources only')
