"""Standalone PTY cancellation probe, started in a fresh interpreter."""
import errno
import os
import pty
import select
import signal
import sys
import time


def converse(argv, env, marker, reply, timeout=15):
    if not 0 < timeout <= 60 or not marker or not reply.endswith(b'\n'):
        raise ValueError('bad probe parameters')
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.execve(argv[0], argv, env)
        except BaseException:
            os._exit(127)
    seen = bytearray()
    sent = False
    reaped = False
    eof = False
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            if not eof and select.select([fd], [], [], .05)[0]:
                try:
                    chunk = os.read(fd, 4096)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    chunk = b''
                if not chunk:
                    eof = True
                else:
                    seen.extend(chunk)
                    if len(seen) > 65536:
                        raise RuntimeError('PTY output limit')
                    if not sent and marker in seen:
                        os.write(fd, reply)
                        sent = True
            elif eof:
                time.sleep(.01)
            if not reaped:
                child, status = os.waitpid(pid, os.WNOHANG)
                if child:
                    reaped = True
            if reaped and eof:
                return os.waitstatus_to_exitcode(status), sent, bytes(seen)
        raise TimeoutError('PTY process or output did not finish')
    finally:
        os.close(fd)
        if not reaped:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid, 0)


def main():
    profile, state, root = sys.argv[1:]
    # Explicit fixture credentials only. The child cannot make Python socket calls.
    env = {'PATH': os.defpath, 'HOME': os.path.dirname(profile), 'LANG': 'C',
           'JARVIS_EBAY_ACCESS_TOKEN': 'fixture', 'JARVIS_PUSHOVER_TOKEN': 'x'*30,
           'JARVIS_PUSHOVER_USER': 'y'*30, 'JARVIS_PUSHOVER_DEVICE': 'test'}
    launcher = '''import sys,runpy
sys.path.insert(0,sys.argv.pop(1))
def guard(event,args):
 if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.sendto','socket.gethostbyaddr'): raise RuntimeError('offline probe')
sys.addaudithook(guard)
runpy.run_module('jarvis_hw.listing_acceptance_v139',run_name='__main__')'''
    status, sent, seen = converse([sys.executable,'-I','-B','-c',launcher,root,'--confirm-live','--profile',profile,'--state-dir',state],env,b'Wpisz ODCZYT',b'STOP\n')
    if status or not sent or b'cancelled' not in seen or b'x'*30 in seen or b'y'*30 in seen or os.path.exists(os.path.join(state,'one_shot.sqlite')):
        raise RuntimeError('cancellation probe failed')
    print('PTY_CANCEL_OK')

if __name__ == '__main__':
    main()
