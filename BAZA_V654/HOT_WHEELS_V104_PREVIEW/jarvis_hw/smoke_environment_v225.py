"""Non-invasive runtime checks. No external commands or credentials."""
import importlib.util
import platform
import shutil
import sqlite3
import ssl
import sys


def inspect_runtime():
    try:
        db = sqlite3.connect(':memory:')
        try: sqlite_ok = db.execute('select 1').fetchone() == (1,)
        finally: db.close()
    except sqlite3.Error: sqlite_ok = False
    try: ssl.create_default_context(); tls_ok = True
    except (OSError, ValueError): tls_ok = False
    return {'apple_silicon': platform.system() == 'Darwin' and platform.machine() == 'arm64',
            'python_supported': sys.version_info >= (3, 10),
            'python_version': '.'.join(map(str, sys.version_info[:3])),
            'sqlite': sqlite_ok, 'tls_context': tls_ok,
            'pillow_available': importlib.util.find_spec('PIL') is not None,
            'tesseract_on_path': shutil.which('tesseract') is not None,
            'swift_on_path': shutil.which('swift') is not None}
