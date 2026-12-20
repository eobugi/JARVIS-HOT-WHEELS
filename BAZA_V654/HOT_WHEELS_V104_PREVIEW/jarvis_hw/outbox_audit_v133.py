"""Cross-check outbox against audited journal and externally retained checkpoint."""
from .auction_state_v122 import audit
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest
from . import delivery_queue_v125 as q
from pathlib import Path

def inspect(outbox,journal,*,expected=None):
    a=audit(journal);intents={x['event_id']:x for x in a['intents']}
    if not Path(outbox).is_file():raise ValueError('Outbox missing')
    rows=q.rows(outbox);ids=set();providers=set()
    for r in rows:
        k=r['id'];s=r['state'];n=r['attempts'];p=r['provider_id'];next_at=r['next_at']
        if k in ids or intents.get(k)!=r['intent']:raise ValueError('Unbound outbox event')
        ids.add(k)
        if s not in ('pending','sending','retry','accepted','acknowledged','unknown','failed','expired') or type(n) is not int or n<0 or (s=='pending')!=(n==0):raise ValueError('Outbox state')
        if timestamp(r['changed'])<timestamp(r['intent']['as_of']):raise ValueError('Outbox time')
        if (s in ('accepted','acknowledged'))!=bool(p) or (s=='retry')!=bool(next_at):raise ValueError('Outbox metadata')
        if next_at and timestamp(next_at)<=timestamp(r['changed']):raise ValueError('Retry time')
        if p:
            if not isinstance(p,str) or p in providers:raise ValueError('Duplicate provider ID')
            providers.add(p)
    if ids!=set(intents):raise ValueError('Missing outbox events; reconcile manually')
    result=dict(journal_head=a['head_sha256'],outbox_sha256=digest(encoded(rows)),events=len(rows),unresolved=sum(r['state'] in ('sending','unknown') for r in rows),acknowledged_local=sum(r['state']=='acknowledged' for r in rows),provider_authentication=False)
    if expected is not None and result!=expected:raise ValueError('External checkpoint mismatch')
    return result
