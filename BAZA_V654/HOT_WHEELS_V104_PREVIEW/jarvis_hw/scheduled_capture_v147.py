"""Run one explicitly authorized V143 tick with durable raw evidence. No push."""
from .monitor_config_v140 import private_dir,validate
from . import durable_schedule_v143 as schedule
from .capture_record_v145 import build,save
from .capture_audit_v148 import audit
from .auction_watch_v119 import timestamp
from .reviewed_auction_v130 import capture as browse_capture

def start(cfg,directory,now,*,authorized=False):
    if authorized is not True:raise ValueError('Explicit authorization required')
    validate(cfg);d=private_dir(directory);timestamp(now)
    (d/'captures').mkdir(mode=0o700,exist_ok=False)
    schedule.start(d/'schedule.sqlite',cfg,now,authorized=True)

def tick(cfg,directory,now,*,clock,capture,mode,authorized=False):
    if authorized is not True or mode not in ('fixture','authorized_read'):raise ValueError('Explicit read authorization required')
    d=private_dir(directory);p=d/'schedule.sqlite';identity=schedule.file_identity(p);pre=audit(cfg,d)
    if not pre['ok'] or (pre['mode'] is not None and pre['mode']!=mode):raise ValueError('Evidence audit or mode mismatch')
    if pre['records'] and timestamp(now)<timestamp(pre['records'][-1]['finished_at']):raise ValueError('Clock before previous capture finished')
    def read(query):
        # V143 has committed its reservation before invoking us. No second tick can claim while reserved.
        schedule.require_identity(p,identity);check=audit(cfg,d)
        if not check['ok'] or not check['reads'] or check['reads'][-1][1:]!=(now,'reserved'):raise ValueError('No matching reservation')
        n=check['reads'][-1][0]
        if check['mode'] is not None and check['mode']!=mode:raise ValueError('Mixed capture mode')
        if check['records'] and timestamp(now)<timestamp(check['records'][-1]['finished_at']):raise ValueError('Clock before previous capture finished')
        result=capture(query)
        if not isinstance(result,dict) or result.get('state')!='received':return {'state':'unavailable'}
        record=build(cfg,n,now,clock(),result,mode=mode)
        schedule.require_identity(p,identity);after=audit(cfg,d)
        if not after['ok'] or after['reads']!=check['reads'] or after['records']!=check['records'] or after['mode']!=check['mode']:raise ValueError('Capture reservation changed')
        save(d/'captures',cfg,record)
        return {'state':'received'}
    state=schedule.tick(p,cfg,now,read=read,authorized=True)
    post=audit(cfg,d)
    return dict(state=state,audit_ok=post['ok'],issues=post['issues'],mode=mode,network_mode_requested=mode=='authorized_read',push=False)

def live_tick(cfg,directory,now,*,clock,env,authorized=False,request=None):
    if authorized is not True:raise ValueError('Explicit read authorization required')
    return tick(cfg,directory,now,clock=clock,capture=lambda q:browse_capture(q,authorized=True,clock=clock,env=env,request=request),mode='authorized_read',authorized=True)
