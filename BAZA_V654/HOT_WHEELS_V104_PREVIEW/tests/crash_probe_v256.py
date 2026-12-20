"""Isolated process for intentional hard-exit fixture tests."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = '''import sys
sys.path[:0]=[sys.argv.pop(1),sys.argv.pop(1)]
def guard(event,args):
 if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.sendto','socket.gethostbyaddr'): raise RuntimeError('offline crash probe')
sys.addaudithook(guard)
exec(compile(sys.argv.pop(1),'<crash-fixture>','exec'))'''

def run(code, *args, timeout=25):
    if type(timeout) is not int or not 1 <= timeout <= 60:
        raise ValueError('invalid timeout')
    env={'PATH':os.defpath,'LANG':'C','HOME':str(Path(args[0]).resolve().parent)}
    return subprocess.run([sys.executable,'-I','-B','-c',LAUNCH,str(ROOT),str(ROOT/'tests'),code,*map(str,args)], cwd=ROOT,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
