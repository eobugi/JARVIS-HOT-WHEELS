"""Verify packaged files before running local code. SHA256 integrity, not a signature."""
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re,sys

def verify(root):
    root=Path(root).resolve(); manifest=root/'RELEASE.sha256'
    if manifest.is_symlink():raise ValueError('Manifest nie może być dowiązaniem')
    names=set()
    for line in manifest.read_text(encoding='utf-8').splitlines():
        digest,sep,name=line.partition('  '); rel=PurePosixPath(name)
        if not sep or not re.fullmatch(r'[a-f0-9]{64}',digest) or not name or rel.is_absolute() or '..' in rel.parts or name!=rel.as_posix() or name in names:raise ValueError('Błędny manifest wydania')
        p=root/name
        if p.is_symlink() or not p.is_file() or any(parent.is_symlink() for parent in p.parents if parent!=root and root in parent.parents):raise ValueError('Brak pliku lub dowiązanie: '+name)
        if sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('Błąd SHA256: '+name)
        names.add(name)
    required={'verify_release.py','START_PROBA.command','START_JARVIS.command','app/ui.py','app/__init__.py'}
    if not required<=names:raise ValueError('Niekompletne wydanie')
    # Detect extra executable source in shipped app, including unlisted subdirectories.
    for p in (root/'app').rglob('*'):
        if p.is_symlink() or p.is_file() and p.relative_to(root).as_posix() not in names and '__pycache__' not in p.parts:raise ValueError('Nieznany plik kodu: '+str(p.relative_to(root)))
    return len(names)
if __name__=='__main__':
    try:print('SHA256 OK:',verify(Path(__file__).parent),'plików')
    except (OSError,ValueError) as e:print(str(e),file=sys.stderr);sys.exit(1)
