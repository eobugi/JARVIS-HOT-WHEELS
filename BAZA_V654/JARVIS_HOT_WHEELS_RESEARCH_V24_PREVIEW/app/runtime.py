"""Local POSIX launcher guard. No external process, install or network call."""
import os, sys, stat, tempfile, fcntl
from pathlib import Path
from contextlib import contextmanager

def preflight(root):
    if sys.version_info < (3,9): raise RuntimeError('Wymagany Python 3.9 lub nowszy')
    root=Path(root).expanduser().resolve()
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if not root.is_dir():raise ValueError('Katalog danych niedostępny')
    with tempfile.NamedTemporaryFile(dir=root,prefix='.write-test-'): pass
    return root

@contextmanager
def exclusive(root):
    p=Path(root)/'.jarvis.lock'
    fd=os.open(p,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('Nieprawidłowa blokada')
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('JARVIS już działa w tym katalogu. Zamknij poprzednią sesję.') from None
        yield
    finally:os.close(fd)
