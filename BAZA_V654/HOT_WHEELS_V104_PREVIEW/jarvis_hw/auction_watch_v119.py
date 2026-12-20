"""Offline eBay DE auction watch: explicit snapshot, policy, diff. No fetching or alerts."""
from datetime import datetime,timedelta,timezone
import re,unicodedata
from .workflow import digest
from .transfer import encoded


def timestamp(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:\d\d)',s):raise ValueError('Timestamp with timezone required')
    if not s.endswith('Z') and (int(s[-5:-3])>23 or int(s[-2:])>59):raise ValueError('Invalid timezone offset')
    try:return datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(timezone.utc)
    except (ValueError,OverflowError) as e:raise ValueError('Invalid timestamp') from e

def normalize(s):return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',s.casefold().replace('ß','ss')).encode('ascii','ignore').decode()))
def cents(x):return type(x) is int and 0<=x<=100_000_000

def snapshot(obj):
    if set(obj)!={'schema','captured_at','source','rows'} or obj['schema']!='jarvis-auction-snapshot-v119' or obj['source'] not in ('manual_review','authorized_export','synthetic_fixture'):raise ValueError('Unknown snapshot')
    now=timestamp(obj['captured_at']);rows=obj['rows'];seen=set()
    if not isinstance(rows,list) or len(rows)>5000:raise ValueError('Snapshot limit')
    for r in rows:
        if set(r)!={'id','url','title','format','status','currency','bid_cents','shipping_cents','declared_quantity','ends_at'}:raise ValueError('Row schema')
        k=r['id']
        if not isinstance(k,str) or not re.fullmatch(r'\d{9,15}',k) or r['url']!='https://www.ebay.de/itm/'+k or k in seen:raise ValueError('Invalid or duplicate eBay listing ID')
        seen.add(k)
        if not isinstance(r['title'],str) or not 1<=len(r['title'])<=500 or r['format'] not in ('auction','fixed','unknown') or r['status'] not in ('active','ended','unknown') or r['currency']!='EUR':raise ValueError('Invalid row')
        if any(r[x] is not None and not cents(r[x]) for x in ('bid_cents','shipping_cents')):raise ValueError('Price must be integer cents or null')
        q=r['declared_quantity']
        if q is not None and (type(q) is not int or not 1<=q<=100000):raise ValueError('Quantity')
        if r['ends_at'] is not None:timestamp(r['ends_at'])
    return now


def evaluate(current,policy,as_of,previous=None):
    captured=snapshot(current);now=timestamp(as_of)
    if set(policy)!={'phrases','max_total_cents','min_quantity','within_seconds','max_snapshot_age_seconds'}:raise ValueError('Explicit policy required')
    phrases=policy['phrases']
    if not isinstance(phrases,list) or not 1<=len(phrases)<=30 or any(not isinstance(p,str) or len(p)>100 or not normalize(p) for p in phrases):raise ValueError('Invalid phrases')
    if not cents(policy['max_total_cents']) or not all(type(policy[k]) is int and 1<=policy[k]<=86400 for k in ('min_quantity','within_seconds','max_snapshot_age_seconds')):raise ValueError('Invalid policy')
    if captured>now or (now-captured).total_seconds()>policy['max_snapshot_age_seconds']:raise ValueError('Future or stale snapshot')
    prior={}
    if previous is not None:
        if snapshot(previous)>=captured or previous['source']!=current['source']:raise ValueError('Invalid snapshot sequence')
        prior={x['id']:x for x in previous['rows']}
    out=[];present=set()
    for r in current['rows']:
        present.add(r['id']);reasons=[];end=timestamp(r['ends_at']) if r['ends_at'] is not None else None;remaining=int((end-now).total_seconds()) if end else None
        total=r['bid_cents']+r['shipping_cents'] if r['bid_cents'] is not None and r['shipping_cents'] is not None else None
        title=' '+normalize(r['title'])+' '
        if ' hot wheels ' not in title:reasons.append('brand_not_explicit')
        if not any(' '+normalize(p)+' ' in title for p in phrases):reasons.append('phrase_mismatch')
        if r['format']!='auction' or r['status']!='active':reasons.append('not_active_auction')
        if remaining is None or not 0<remaining<=policy['within_seconds']:reasons.append('outside_end_window_or_unknown')
        if total is None or total>policy['max_total_cents']:reasons.append('cost_over_limit_or_unknown')
        if r['declared_quantity'] is None or r['declared_quantity']<policy['min_quantity']:reasons.append('quantity_below_limit_or_unknown')
        old=prior.get(r['id']);fields=[k for k in r if old is not None and r[k]!=old[k]]
        out.append(dict(id=r['id'],url=r['url'],title=r['title'],remaining_seconds=remaining,current_total_cents=total,declared_quantity=r['declared_quantity'],eligible=not reasons,reasons=reasons,change='new' if old is None else 'changed' if fields else 'unchanged',changed_fields=fields))
    out.sort(key=lambda r:(not r['eligible'],r['remaining_seconds'] if r['remaining_seconds'] is not None else 10**12,r['id']))
    return dict(schema='jarvis-auction-watch-v119',as_of=as_of,source=current['source'],snapshot_sha256=digest(encoded(current)),previous_sha256=digest(encoded(previous)) if previous else None,policy_sha256=digest(encoded(policy)),rows=out,missing_from_snapshot=sorted(set(prior)-present),source_verified=False,prices_are_current_bids_not_sold=True,notifications_sent=False,automatic_bidding=False)
