"""Recheck latest audited auction state before sending; only known rejection can retry."""
from datetime import timedelta
from .auction_state_v122 import audit
from .auction_watch_v119 import timestamp,evaluate
from . import delivery_queue_v125 as q

def bound_rows(path,intents):
    rows=q.rows(path)
    if any(intents.get(r['id'])!=r['intent'] for r in rows):raise ValueError('Outbox not consistent with journal')
    return rows

def iso(t):return t.isoformat(timespec='seconds')

def dispatch(path,journal,now,transport,*,allow_synthetic=False,max_attempts=3,clock=None):
    if type(max_attempts) is not int or not 1<=max_attempts<=10:raise ValueError('Invalid attempt limit')
    t=timestamp(now);a=audit(journal)
    if not a['runs']:return []
    if a['source']=='synthetic_fixture' and not allow_synthetic:raise ValueError('Synthetic data cannot be dispatched by default')
    latest=a['runs'][-1]['record']['packet']['snapshot']; results=[]
    try:evaluate(latest,a['profile']['policy'],now)
    except ValueError:return [] # stale/future snapshot: fail closed
    by_id={x['id']:x for x in latest['rows']}
    intents={i['event_id']:i for i in a['intents']};urgent={i['listing_id'] for i in a['intents'] if i['priority']=='urgent'}
    queue_identity=q.identity(path)
    for e in sorted(bound_rows(path,intents),key=lambda x:x['intent']['priority']!='urgent'):
        i=e['intent'];key=e['id']
        if intents.get(key)!=i:raise ValueError('Outbox not consistent with journal')
        if e['state'] not in ('pending','retry'):continue
        at=clock() if clock is not None else now
        current=timestamp(at)
        if current<t:break
        t=current
        # Never dispatch against a superseded journal or an expired snapshot.
        if audit(journal)['head_sha256']!=a['head_sha256']:break
        try:evaluate(latest,a['profile']['policy'],at)
        except ValueError:break
        if q.identity(path)!=queue_identity:raise ValueError('Outbox replaced')
        current_row=next((r for r in bound_rows(path,intents) if r['id']==key),None)
        if current_row!=e:raise ValueError('Outbox changed before claim')
        if not q.claim(path,key,at,expected=e,expected_identity=queue_identity):continue
        claimed=dict(e,state='sending',attempts=e['attempts']+1,changed=at,next_at=None)
        def finish(state,**kw):
            q.finish(path,key,at,state,expected=claimed,expected_identity=queue_identity,**kw)
        # A slow SQLite reservation must not preserve an obsolete time check.
        try:
            fresh=clock() if clock is not None else at
            current=timestamp(fresh)
            if current<t:raise ValueError('Clock rollback after reservation')
            at=fresh;t=current
            if audit(journal)['head_sha256']!=a['head_sha256']:raise ValueError('Journal changed')
            report=evaluate(latest,a['profile']['policy'],at)
        except (ValueError,StopIteration):
            if q.identity(path)!=queue_identity or next((r for r in bound_rows(path,intents) if r['id']==key),None)!=claimed:raise ValueError('Outbox claim changed; do not retry')
            finish('expired',note='Freshness check failed');results.append('expired');break
        if q.identity(path)!=queue_identity or next((r for r in bound_rows(path,intents) if r['id']==key),None)!=claimed:raise ValueError('Outbox claim changed; do not retry')
        row=next((x for x in report['rows'] if x['id']==i['listing_id'] and x['eligible']),None)
        if e['attempts']>=max_attempts:
            finish('failed');results.append('failed');continue
        if not row or (i['priority']=='normal' and i['listing_id'] in urgent) or row['remaining_seconds']>i['window_seconds'] or (i['priority']=='normal' and row['remaining_seconds']<=min(a['profile']['windows_seconds'])):
            finish('expired',note='No longer eligible or superseded');results.append('expired');continue
        end=timestamp(by_id[i['listing_id']]['ends_at'])
        payload=dict(i,current_total_cents=row['current_total_cents'],remaining_seconds=row['remaining_seconds'],title=row['title'],declared_quantity=row['declared_quantity'],as_of=at)
        try:reply=transport(payload)
        except Exception:reply={'state':'unknown'}
        if q.identity(path)!=queue_identity or next((r for r in bound_rows(path,intents) if r['id']==key),None)!=claimed:raise ValueError('Outbox claim changed after transport; outcome unknown, do not retry')
        state=reply.get('state') if isinstance(reply,dict) else None
        if state=='accepted' and isinstance(reply.get('provider_id'),str) and reply['provider_id']:
            finish('accepted',provider_id=reply['provider_id']);results.append('accepted')
        elif state=='rejected_retry':
            delay=reply.get('retry_after',60)
            if type(delay) is int and 1<=delay<=3600 and e['attempts']+1<max_attempts and t+timedelta(seconds=delay)<end:
                finish('retry',next_at=iso(t+timedelta(seconds=delay)));results.append('retry')
            else:finish('failed');results.append('failed')
        elif state=='failed':finish('failed');results.append('failed')
        else:finish('unknown');results.append('unknown')
    return results
