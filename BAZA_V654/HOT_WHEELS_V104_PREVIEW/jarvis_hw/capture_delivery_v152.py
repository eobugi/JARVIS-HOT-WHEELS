"""Explicit one-shot delivery from scheduled capture, using existing V137 ledger."""
import os
from pathlib import Path
from .capture_approval_v151 import verify
from .monitor_config_v140 import private_dir,private_file
from .one_shot_v137 import deliver
from .transfer import encoded
from .auction_watch_v119 import timestamp


def send_reviewed(cfg,capture_dir,alarm_dir,approval,confirmation,*,clock,authorized=False,transport,env=None):
    if authorized is not True: raise ValueError('Explicit authorization required')
    d=private_dir(alarm_dir)
    started=clock()
    ev,p=verify(cfg,capture_dir,approval,started,confirmation)
    last=timestamp(started)
    def checked_clock():
        nonlocal last
        value=clock();current=timestamp(value)
        if current<last:raise ValueError('Clock rollback during delivery')
        last=current
        return value
    if approval['selection']['mode']!='authorized_read': raise ValueError('Fixture cannot send')
    ledger=d/'one_shot.sqlite'
    if ledger.exists() or ledger.is_symlink(): private_file(ledger)
    # Immutable local record written before external call. Same approval cannot be reused.
    path=d/('scheduled_approval_'+approval['approval_code']+'.json')
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:
        f.write(encoded(approval)+b'\n');f.flush();os.fsync(f.fileno())
    fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    def guarded(*args,**kwargs):
        at=checked_clock()
        verify(cfg,capture_dir,approval,at,confirmation)
        remaining=int((timestamp(p['ends_at'])-timestamp(at)).total_seconds())-20
        kwargs['remaining']=min(kwargs['remaining'],remaining)
        return transport(*args,**kwargs)
    return deliver(ledger,p,ev,cfg['profile'],'SEND '+p['approval_code'],clock=checked_clock,authorized=True,transport=guarded,env=env)
