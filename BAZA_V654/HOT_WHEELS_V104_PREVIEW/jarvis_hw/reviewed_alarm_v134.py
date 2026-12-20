"""One reviewed auction cycle, offline simulation only. No live eBay or Pushover requests."""
import argparse,json,fcntl
from pathlib import Path
from . import reviewed_auction_v130 as review, auction_state_v122 as j, delivery_queue_v125 as q, delivery_worker_v126 as w, alert_budget_v132 as budget, outbox_audit_v133 as audit
from .auction_workbench_v124 import load
from .transfer import encoded,write_new
from .workflow import digest

def cycle(directory,evidence,profile,now):
    packet=review.verify(evidence,now)
    d=Path(directory);d.mkdir(mode=0o700,parents=False,exist_ok=True)
    if d.is_symlink():raise ValueError('Directory symlink')
    with open(d/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # Only a dedicated simulation directory, never share with a real delivery worker.
        marker=d/'simulation.marker'
        if not marker.exists():
            if any(p.name!='cycle.lock' for p in d.iterdir()):raise ValueError('Nonempty directory')
            marker.write_text('offline simulation only\n')
        elif marker.read_text()!='offline simulation only\n':raise ValueError('Wrong mode')
        jp=d/'watch.sqlite';qp=d/'outbox.sqlite';bp=d/'budget.sqlite'
        if any(x.is_symlink() for x in d.iterdir()):raise ValueError('Simulation symlink')
        if jp.exists() or qp.exists():
            audit.inspect(qp,jp)
            history=j.audit(jp)
            saved=[]
            for path in d.glob('evidence_*.json'):
                obj=load(path)
                if path.name!='evidence_'+digest(encoded(obj))+'.json':raise ValueError('Evidence filename mismatch')
                saved.append(review.verify(obj,obj['as_of']))
            if any(run['record']['packet'] not in saved for run in history['runs']):raise ValueError('Missing prior evidence')
        ep=d/('evidence_'+digest(encoded(evidence))+'.json')
        if not ep.exists():write_new(ep,evidence)
        elif load(ep)!=evidence:raise ValueError('Evidence file mismatch')
        ingest=j.ingest(jp,packet,profile,now);q.sync(qp,jp,now)
        messages=[]
        def fake(payload):
            messages.append(payload)
            return dict(state='accepted',provider_id='SIMULATED_'+payload['event_id'])
        outcomes=w.dispatch(qp,jp,now,budget.wrap(bp,fake))
        checkpoint=audit.inspect(qp,jp)
        return dict(mode='offline_simulation',notifications_sent=False,prices_are_sold=False,source_authenticated=False,ingest_replayed=ingest['replayed'],simulated_messages=messages,outcomes=outcomes,checkpoint=checkpoint)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--evidence',required=True);p.add_argument('--profile',required=True);p.add_argument('--as-of',required=True);p.add_argument('--directory',required=True);a=p.parse_args(argv)
    print(json.dumps(cycle(a.directory,load(a.evidence),load(a.profile),a.as_of),ensure_ascii=False))
if __name__=='__main__':main()
