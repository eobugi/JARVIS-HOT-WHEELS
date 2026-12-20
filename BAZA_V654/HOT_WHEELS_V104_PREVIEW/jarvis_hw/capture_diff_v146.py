"""Read-only changes between capture pages, never infer sale or verified quantity."""
from .capture_record_v145 import verify
from .auction_watch_v119 import timestamp,normalize

def compare(cfg,current,now,previous=None):
    cur=verify(cfg,current);t=timestamp(now);cap=timestamp(current['captured_at'])
    age=(t-cap).total_seconds()
    if t<timestamp(current['finished_at']) or not 0<=age<=cfg['profile']['policy']['max_snapshot_age_seconds']:raise ValueError('Stale/future capture')
    prior={}
    if previous is not None:
        old=verify(cfg,previous)
        if previous['number']+1!=current['number'] or timestamp(previous['finished_at'])>timestamp(current['started_at']) or previous['mode']!=current['mode']:raise ValueError('Capture sequence')
        prior={r['id']:r for r in old['rows']}
    rows=[];seen=set();policy=cfg['profile']['policy']
    for r in cur['rows']:
        k=r['id'];seen.add(k);o=prior.get(k);changes=[f for f in ('title','bid_cents','shipping_cents','ends_at') if o is not None and r[f]!=o[f]]
        remaining=int((timestamp(r['ends_at'])-t).total_seconds()) if r['ends_at'] else None
        total=r['bid_cents']+r['shipping_cents'] if r['bid_cents'] is not None and r['shipping_cents'] is not None else None
        reasons=[];title=' '+normalize(r['title'])+' '
        if ' hot wheels ' not in title or not any(' '+normalize(p)+' ' in title for p in policy['phrases']):reasons.append('niezgodny_tytul')
        if total is None or total>policy['max_total_cents']:reasons.append('koszt_nieznany_lub_za_wysoki')
        if remaining is None or not 0<remaining<=policy['within_seconds']:reasons.append('poza_oknem_lub_nieznany_termin')
        rows.append(dict(id=k,title=r['title'],url=r['url'],total_cents=total,remaining_seconds=remaining,change='new' if o is None else 'changed' if changes else 'unchanged',changed_fields=changes,review_candidate=not reasons,reasons=reasons+['ilosc_i_aktywnosc_wymagaja_sprawdzenia'],eligible_for_alarm=False))
    return dict(rows=rows,not_seen=sorted(set(prior)-seen),has_next=cur['has_next'],skipped=cur['skipped'],age_seconds=age,prices_are_sold=False,source_authenticated=False,mode=current['mode'])
