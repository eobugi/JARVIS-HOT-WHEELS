"""Prepare unconfirmed local event drafts; explicit confirmation and replay, never write sources."""
from copy import deepcopy
from . import portfolio_sources_v87 as src,operations_v86 as ops
from .listing_register_v77 import fields,note
from .transfer import encoded
from .workflow import digest
from app.search import iso


def prepare(specs,collection,event):
    loaded=src.load(specs)
    if collection not in {x['id'] for x in loaded}:raise ValueError('Unknown collection')
    if not isinstance(event,dict) or event.get('confirmed') is not False or event.get('type') not in ('storage','listing','order','shipment','adjustment','return','cancellation','relist_review'):raise ValueError('Unconfirmed supported event required')
    note(event.get('evidence')); day=iso(event.get('on'))
    if day!=iso(loaded[0]['report']['as_of']):raise ValueError('Draft date must match common report date; extend source reports first')
    return dict(schema='jarvis-portfolio-event-draft-v90',portfolio_sha256=src.binding(loaded),collection=collection,event=deepcopy(event),remote_actions=False,applied=False)


def preview(specs,draft,*,confirmation=None):
    fields(draft,'schema portfolio_sha256 collection event remote_actions applied')
    if draft['schema']!='jarvis-portfolio-event-draft-v90' or draft['remote_actions'] is not False or draft['applied'] is not False or confirmation!='CONFIRM_LOCAL_REPLAY':raise ValueError('Explicit local replay confirmation required')
    if draft!=prepare(specs,draft['collection'],draft['event']):raise ValueError('Draft stale or changed')
    loaded=src.load(specs)
    if src.binding(loaded)!=draft['portfolio_sha256']:raise ValueError('Portfolio changed')
    target=next(s for s in loaded if s['id']==draft['collection']);spec=next(s for s in specs if s['id']==target['id'])
    ledger=deepcopy(target['ledger']);ledger['schema']='jarvis-operations-v86';event=deepcopy(draft['event']);event['confirmed']=True;ledger['events'].append(event)
    result=ops.replay(spec['receipt'],spec['batch'],ledger)
    candidate=deepcopy(loaded);changed=next(s for s in candidate if s['id']==target['id']);changed.update(report=result,ledger=ledger)
    if event['type']=='relist_review':changed['photos']=sorted(set(changed['photos'])|{p['sha256'] for p in event['photos']})
    src.validate(candidate)
    return dict(schema='jarvis-portfolio-event-preview-v90',draft_sha256=digest(encoded(draft)),collection=target['id'],ledger=ledger,report=result,applied=False,remote_actions=False)


def main():
    import argparse,json
    from .workflow import read_input
    from .transfer import write_new
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    d=sub.add_parser('prepare');d.add_argument('sources');d.add_argument('collection');d.add_argument('event');d.add_argument('--out',required=True)
    v=sub.add_parser('preview');v.add_argument('sources');v.add_argument('draft');v.add_argument('--confirmation',required=True);v.add_argument('--out',required=True)
    a=p.parse_args();specs=json.loads(read_input(a.sources))
    result=prepare(specs,a.collection,json.loads(read_input(a.event))) if a.command=='prepare' else preview(specs,json.loads(read_input(a.draft)),confirmation=a.confirmation)
    write_new(a.out,result);print(a.out)
if __name__=='__main__':main()
