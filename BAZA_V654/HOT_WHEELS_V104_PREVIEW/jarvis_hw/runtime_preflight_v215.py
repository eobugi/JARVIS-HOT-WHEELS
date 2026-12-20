"""Offline runtime checks for isolated Apple Silicon alarm acceptance."""
import os,platform,sys,ssl,sqlite3
from pathlib import Path
from contextlib import closing
from .release_verify_v212 import verify
from .monitor_config_v140 import private_dir


def state_directory(root, directory):
    p=private_dir(directory)
    root=Path(root).resolve()
    if p.resolve().is_relative_to(root) or root.is_relative_to(p.resolve()):
        raise ValueError('State and release must be separate')
    return p


def preflight(root, directory=None, expected_manifest=None):
    r=verify(root,expected_manifest)
    platform_ok=(platform.system(),platform.machine())==('Darwin','arm64')
    python_ok=sys.version_info >= (3,10)
    tls_ok=False;sqlite_ok=False;tty=False
    try: ssl.create_default_context();tls_ok=True
    except (OSError,ValueError):pass
    try:
        with closing(sqlite3.connect(':memory:')) as db: sqlite_ok=db.execute('SELECT 1').fetchone()==(1,)
    except sqlite3.Error:pass
    try:
        with open('/dev/tty','r') as t:tty=t.isatty()
    except OSError:pass
    state_ok=False
    if directory is not None:
        try:state_directory(root,directory);state_ok=True
        except (OSError,ValueError):pass
    return dict(release_complete=r['complete'],manifest_sha256=r['manifest_sha256'],matched=r['matched'],expected=r['expected'],apple_silicon_runtime=platform_ok,python_supported=python_ok,tls_context=tls_ok,sqlite=sqlite_ok,controlling_tty=tty,private_external_state=state_ok,local_ready=all((r['complete'],platform_ok,python_ok,tls_ok,sqlite_ok,tty,state_ok)),network_used=False,physical_verified=False,source_authenticated=False)
