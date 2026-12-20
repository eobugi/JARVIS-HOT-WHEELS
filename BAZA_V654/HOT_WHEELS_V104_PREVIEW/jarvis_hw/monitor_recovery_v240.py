"""Read-only bounded monitor recovery diagnosis. Never read eBay or send a push."""
import sqlite3
from .capture_audit_v148 import audit
from .monitor_config_v140 import validate,private_dir,private_file
from .transfer import encoded
from .workflow import digest

ISSUES={'unexpected_capture_file','read_budget_exceeded','read_sequence','invalid_read_state','unresolved_prior_read','capture_without_committed_read','invalid_capture','missing_capture','orphan_capture'}
STATES={'received','reserved','unavailable'}

def identity(directory):
    d=private_dir(directory).resolve();p=private_file(d/'schedule.sqlite');st=p.stat()
    return digest(encoded([str(d),st.st_dev,st.st_ino]))

def inspect(cfg,directory):
    key=validate(cfg)
    base=dict(schema='jarvis-monitor-recovery-v240',config_sha256=key,limit=cfg['max_reads'],interval_seconds=cfg['interval_seconds'],read_only=True,push=False,network=False,source_authenticated=False)
    try:
        session=identity(directory)
        a=audit(cfg,directory)
        if identity(directory)!=session:raise ValueError('Session changed')
        if len(a['reads'])>20 or any(type(n) is not int or not 1<=n<=20 or s not in STATES for n,t,s in a['reads']) or not set(a['issues'])<=ISSUES:
            raise ValueError('Unsafe state')
        rows=[list(r) for r in a['reads']]
        state='healthy'
        if not a['ok']:state='inconsistent'
        elif a['stopped']:state='stopped'
        elif a['unresolved']:state='interrupted' if rows[-1][2]=='reserved' else 'unavailable'
        elif len(rows)>=cfg['max_reads']:state='complete'
        base.update(session_sha256=session,state=state,reads=rows,committed=[dict(number=r['number'],sha256=digest(encoded(r)),finished_at=r['finished_at']) for r in a['records']],issues=sorted(set(a['issues'])),stopped=a['stopped'],remaining=max(0,cfg['max_reads']-len(rows)))
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error,OverflowError,UnicodeError):
        base.update(session_sha256=None,state='unreadable',reads=None,committed=[],issues=['local_state_unreadable'],stopped=None,remaining=None)
    return dict(base,snapshot_sha256=digest(encoded(base)))
