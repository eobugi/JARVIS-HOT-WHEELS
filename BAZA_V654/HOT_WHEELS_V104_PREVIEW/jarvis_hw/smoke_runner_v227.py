"""Time-limited child with minimal environment and strictly filtered result."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from .smoke_worker_v226 import TASKS


def child_env(home):
    # No inherited credentials, Python path, proxies, or provider tokens.
    return {'PATH': os.defpath, 'HOME': str(home), 'TMPDIR': str(home), 'LANG': 'C', 'LC_ALL': 'C'}


def run_task(task, timeout=45):
    if task not in TASKS or type(timeout) is not int or not 1 <= timeout <= 120:
        raise ValueError('Invalid smoke task')
    app = Path(__file__).resolve().parents[1]
    result = {'task': task, 'state': 'failed'}
    try:
        with tempfile.TemporaryDirectory(prefix='jarvis-smoke-') as d:
            # -I disables environment-based module injection; -B avoids changing release.
            launcher = 'import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module("jarvis_hw.smoke_worker_v226",run_name="__main__")'
            p = subprocess.run([sys.executable, '-I', '-B', '-c', launcher, str(app), task],
                               cwd=d, env=child_env(d), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
            if p.returncode == 0 and len(p.stdout) <= 1024:
                x = json.loads(p.stdout)
                if x == {'task': task, 'passed': True, 'simulation': True} and x['passed'] is True and x['simulation'] is True:
                    result['state'] = 'passed'
    except subprocess.TimeoutExpired: result['state'] = 'timeout'
    except (OSError, ValueError, UnicodeError): pass
    return result
