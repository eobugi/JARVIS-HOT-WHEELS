"""Polish operator CLI: start, one explicitly approved read, status, stop. Never send alarms."""
import argparse,json,os,getpass,warnings,sqlite3,time
from datetime import datetime,timezone
from pathlib import Path
from .monitor_config_v140 import load,validate
from .scheduled_capture_v147 import start,live_tick
from .capture_audit_v148 import audit
from .capture_diff_v146 import compare
from .durable_schedule_v143 import stop

def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def status(cfg,directory,at):
    a=audit(cfg,directory);records=a['records'];latest=None
    if a['ok'] and records and not a['unresolved'] and not a['stopped']:
        try:latest=compare(cfg,records[-1],at,records[-2] if len(records)>1 else None)
        except ValueError:pass
    return dict(tryb='ODCZYTOWY',spojnosc=a['ok'],problemy=a['issues'],odczyty=[dict(nr=n,czas=t,stan=s) for n,t,s in a['reads']],zatrzymany=a['stopped'],nierozstrzygniety=a['unresolved'],ostatnie_wyniki=latest,zrodlo=a['mode'],wysylka=False,priorytet_M1='Najpierw fizyczny alarm V129, potem autoryzowany eBay DE, następnie V139.')
def run_bounded(cfg,directory,*,clock,wait,read,authorized=False):
    """Foreground only; use existing durable budget. No implicit retry or background work."""
    if authorized is not True:raise ValueError('Explicit session authorization required')
    validate(cfg);states=[]
    for _ in range(cfg['max_reads']):
        a=audit(cfg,directory)
        if not a['ok']:return dict(state='audit_blocked',states=states,push=False)
        if a['stopped'] or a['unresolved']:return dict(state='stopped' if a['stopped'] else 'previous_read_unresolved',states=states,push=False)
        if len(a['reads'])>=cfg['max_reads']:return dict(state='complete',states=states,push=False)
        at=clock();x=read(at)
        if not isinstance(x,dict) or x.get('state') not in ('received','unavailable','stopped','not_due','complete','clock_blocked','previous_read_unresolved'):
            return dict(state='audit_blocked',states=states,push=False)
        states.append(x['state'])
        if x.get('audit_ok') is not True or x['state']!='received':return dict(state=x['state'] if x.get('audit_ok') is True else 'audit_blocked',states=states,push=False)
        after=audit(cfg,directory)
        if not after['ok'] or after['unresolved'] or after['stopped']:return dict(state='stopped' if after['stopped'] else 'audit_blocked',states=states,push=False)
        if after['reads']!=a['reads']+[(len(a['reads'])+1,at,'received')] or after['records'][:-1]!=a['records'] or len(after['records'])!=len(a['records'])+1:
            return dict(state='audit_blocked',states=states,push=False)
        if len(after['reads'])>=cfg['max_reads']:return dict(state='complete',states=states,push=False)
        wait(cfg['interval_seconds'])
    return dict(state='bounded_exit',states=states,push=False)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',required=True);p.add_argument('--state-dir',required=True);p.add_argument('action',choices=['start','tick','run','status','stop']);p.add_argument('--approve',action='store_true');a=p.parse_args(argv)
    if a.action!='status' and not a.approve:p.error('Wymagana jawna zgoda --approve')
    try:
        cfg=load(a.config);d=Path(a.state_dir)
        if a.action=='start':start(cfg,d,now(),authorized=True);result={'stan':'utworzono_harmonogram','wysylka':False}
        elif a.action=='stop':
            from .monitor_config_v140 import private_dir
            stop(private_dir(d)/'schedule.sqlite');result={'stan':'zatrzymano','wysylka':False}
        elif a.action in ('tick','run'):
            env=dict(os.environ)
            with warnings.catch_warnings():
                warnings.simplefilter('error',getpass.GetPassWarning)
                if not env.get('JARVIS_EBAY_ACCESS_TOKEN'):env['JARVIS_EBAY_ACCESS_TOKEN']=getpass.getpass('Token eBay (lokalnie, nie w czacie): ')
            def read(at):return live_tick(cfg,d,at,clock=now,env=env,authorized=True)
            result=read(now()) if a.action=='tick' else run_bounded(cfg,d,clock=now,wait=time.sleep,read=read,authorized=True)
        else:result=status(cfg,d,now())
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result.get('audit_ok',result.get('spojnosc',True)) and result.get('state') not in ('unavailable','audit_blocked','previous_read_unresolved') else 1
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error,EOFError,getpass.GetPassWarning):print('{"stan":"blad_lokalny_lub_zrodla","wysylka":false}');return 1
if __name__=='__main__':raise SystemExit(main())
