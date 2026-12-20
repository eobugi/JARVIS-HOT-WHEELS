"""Local acceptance desk. Live actions require Apple Silicon, tty, and exact consent."""
import argparse,getpass,json,warnings,tempfile,sqlite3
from datetime import datetime,timezone
from pathlib import Path
from .runtime_preflight_v215 import preflight,state_directory
from . import alarm_trial_store_v216 as ledger,alarm_trial_send_v217 as sender,alarm_trial_observe_v218 as observer
from .handoff_v214 import resume
from .alarm_acceptance_v129 import demo as old_demo
ROOT=Path(__file__).resolve().parents[2]

def rehearsal():
    h='0'*64;mode='simulation';env=dict(JARVIS_PUSHOVER_TOKEN='A'*30,JARVIS_PUSHOVER_USER='B'*30,JARVIS_PUSHOVER_DEVICE='iphone')
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'trial.sqlite';ledger.create(p,h,mode)
        def fake(*a,**k):return {'state':'accepted','provider_id':'R'*30}
        for priority in ('normal','urgent'):
            sender.run(p,h,mode,priority,authorized=True,transport=fake,env=env)
            observer.observe(p,h,mode,priority,seen=True,heard=True,locked=True,ack=priority=='urgent',confirmed=True)
        observer.poll(p,h,mode,'2026-01-01T00:00:00Z',authorized=True,lookup=lambda receipt,**k:dict(state='acknowledged',receipt=receipt),env=env)
        return dict(trial=ledger.summary(p,h,mode),legacy=old_demo(),network_used=False,notification_sent=False)

def credentials(action):
    keys=['JARVIS_PUSHOVER_TOKEN'] if action=='receipt' else ['JARVIS_PUSHOVER_TOKEN','JARVIS_PUSHOVER_USER']
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        env={k:getpass.getpass(k+': ') for k in keys}
    env['JARVIS_PUSHOVER_DEVICE']='iphone';return env

def consent(phrase):
    with open('/dev/tty','r') as inp,open('/dev/tty','w') as out:
        out.write('Wpisz '+phrase+' aby zatwierdzic: ');out.flush();return inp.readline().strip()==phrase

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['resume','preflight','demo','start','status','normal','urgent','observe-normal','observe-urgent','receipt']);p.add_argument('--state-dir');p.add_argument('--expected-manifest');p.add_argument('--seen',action='store_true');p.add_argument('--heard',action='store_true');p.add_argument('--locked',action='store_true');p.add_argument('--ack',action='store_true');p.add_argument('--confirm-live',action='store_true');a=p.parse_args(argv)
    try:
        if a.action=='resume':r=resume(ROOT)
        elif a.action=='demo':r=rehearsal()
        elif a.action=='preflight':r=preflight(ROOT,a.state_dir,a.expected_manifest)
        else:
            if not a.expected_manifest:raise ValueError('External manifest anchor required')
            d=state_directory(ROOT,a.state_dir);p=d/'alarm_trial_v219.sqlite';check=preflight(ROOT,d,a.expected_manifest);h=check['manifest_sha256'];mode='local'
            if not check['local_ready']:raise ValueError('Local runtime not ready')
            if a.action=='status':r=ledger.summary(p,h,mode)
            elif a.action=='start':
                # Explicit declaration that the manual web checks have succeeded, not proof.
                if not consent('START PO TESTACH WWW'):return 1
                ledger.create(p,h,mode);r=ledger.summary(p,h,mode)
            elif a.action.startswith('observe-'):
                tag=ledger.summary(p,h,mode)['tag']
                if not consent('POTWIERDZAM ODBIOR '+tag+' '+a.action[8:].upper()):return 1
                r=observer.observe(p,h,mode,a.action[8:],seen=a.seen,heard=a.heard,locked=a.locked,ack=a.ack,confirmed=True)
            else:
                trials=ledger.summary(p,h,mode)['trials']
                if a.action=='receipt':
                    if trials.get('urgent',{}).get('state')!='accepted' or trials['urgent']['receipt_state'] in ('acknowledged','expired'):raise ValueError('No pending receipt lookup')
                elif a.action in trials or (a.action=='urgent' and not (trials.get('normal',{}).get('state')=='accepted' and trials['normal']['observed'])):raise ValueError('Attempt not eligible')
                if not a.confirm_live or not consent('TEST '+a.action.upper()):return 1
                env=credentials(a.action)
                if a.action=='receipt':r=observer.poll(p,h,mode,datetime.now(timezone.utc).isoformat(timespec='seconds'),authorized=True,env=env)
                else:r=sender.run(p,h,mode,a.action,authorized=True,env=env)
        print(json.dumps(r,ensure_ascii=True));return 0 if r.get('state') not in ('failed','unknown','superseded') and (a.action!='preflight' or r['local_ready']) else 1
    except (OSError,ValueError,TypeError,KeyError,EOFError,sqlite3.Error,getpass.GetPassWarning):
        print('{"state":"local_error","details_omitted":true}');return 2
if __name__=='__main__':raise SystemExit(main())
