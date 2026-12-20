"""Bound a test subprocess; preserve output and distinguish timeout from exit."""
import os
import signal
import subprocess
import time


def run(argv, *, cwd, env, log, timeout):
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise ValueError('invalid timeout')
    started=time.monotonic()
    with open(log,'xb') as out:
        p=subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            rc=p.wait(timeout=timeout)
            status='exited'
        except subprocess.TimeoutExpired:
            status='timeout'
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            rc=p.wait()
        except BaseException:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait()
            raise
    return {'state':status,'returncode':rc,'seconds':round(time.monotonic()-started,3)}
