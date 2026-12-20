"""Single explicit M1 acceptance actions. No secret output and no scheduled sending."""
import argparse,json,getpass,os,tempfile,warnings
from pathlib import Path
from .pushover_v127 import send,receipt_status
from .ebay_browse_v128 import probe
from .auction_state_v122 import audit,ingest
from . import delivery_queue_v125 as queue,delivery_worker_v126 as worker

def demo():
    fixture=Path(__file__).resolve().parents[1]/'checkpoints/V124_SYNTHETIC/watch.sqlite3'
    source=audit(fixture)
    if source['source']!='synthetic_fixture':raise ValueError('Not a synthetic fixture')
    with tempfile.TemporaryDirectory() as d:
        j=Path(d)/'journal.sqlite';q=Path(d)/'outbox.sqlite';events=[];runs=[]
        def fake(payload):
            events.append(payload['priority']);return {'state':'accepted','provider_id':'SIMULATED'+payload['priority']}
        for entry in source['runs']:
            r=entry['record'];now=r['as_of'];ingest(j,r['packet'],source['profile'],now);queue.sync(q,j,now)
            runs.append(worker.dispatch(q,j,now,fake,allow_synthetic=True))
        for item in queue.rows(q):
            if item['intent']['priority']=='urgent' and item['state']=='accepted':queue.acknowledge(q,item['id'],now,item['provider_id'])
        states=[dict(priority=x['intent']['priority'],state=x['state']) for x in queue.rows(q)]
        return dict(state='simulation',messages=events,runs=runs,simulated_outbox=states,notifications_sent=False,provider_acknowledgment_verified=False)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['demo','push-normal','push-urgent','ebay-probe','receipt']);p.add_argument('--confirm-live',action='store_true');p.add_argument('--query',default='Hot Wheels Sammlung');p.add_argument('--receipt');a=p.parse_args(argv)
    if a.action=='demo':r=demo()
    else:
        if not a.confirm_live:p.error('Live action requires --confirm-live')
        env=dict(os.environ)
        keys=['JARVIS_EBAY_ACCESS_TOKEN'] if a.action=='ebay-probe' else ['JARVIS_PUSHOVER_TOKEN'] if a.action=='receipt' else ['JARVIS_PUSHOVER_TOKEN','JARVIS_PUSHOVER_USER','JARVIS_PUSHOVER_DEVICE']
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error',getpass.GetPassWarning)
                for k in keys:
                    if not env.get(k):env[k]=getpass.getpass(k+': ')
            if a.action=='ebay-probe':r=probe(a.query,authorized=True,env=env)
            elif a.action=='receipt':r=receipt_status(a.receipt,authorized=True,env=env)
            else:r=send('TEST JARVIS: to jest symulacja, nie prawdziwa aukcja.', 'urgent' if a.action=='push-urgent' else 'normal',authorized=True,env=env,remaining=60)
        except (ValueError,EOFError,getpass.GetPassWarning):r={'state':'configuration_error'}
    print(json.dumps(r,ensure_ascii=False));return 0 if r['state'] in ('simulation','accepted','received','acknowledged','pending','expired') else 1
if __name__=='__main__':raise SystemExit(main())
