"""Explicit conditional stop of a readable schedule; no reset, retry or cancellation of in-flight reads."""
from .monitor_recovery_v240 import inspect,identity
from .monitor_config_v140 import private_dir,private_file
from .durable_schedule_v143 import store

def stop_checked(cfg,directory,expected,confirmation):
    s=inspect(cfg,directory)
    if s['snapshot_sha256']!=expected or confirmation!='STOP '+expected:raise ValueError('Exact current snapshot confirmation required')
    if s['reads'] is None:raise ValueError('Unreadable schedule; preserve files')
    d=private_dir(directory);p=private_file(d/'schedule.sqlite')
    with store(p) as db:
        if identity(d)!=s['session_sha256']:raise ValueError('Session changed')
        meta=db.execute('SELECT config,stopped FROM schedule WHERE id=1').fetchone()
        rows=[list(x) for x in db.execute('SELECT n,at,state FROM reads ORDER BY n')]
        if meta!=(s['config_sha256'],int(s['stopped'])) or rows!=s['reads']:raise ValueError('Schedule changed')
        if not s['stopped']:
            if db.execute('UPDATE schedule SET stopped=1 WHERE id=1 AND stopped=0').rowcount!=1:raise ValueError('Stop failed')
    return dict(state='already_stopped' if s['stopped'] else 'stopped',in_flight_not_cancelled=True,automatic_reset=False,push=False,network=False)
