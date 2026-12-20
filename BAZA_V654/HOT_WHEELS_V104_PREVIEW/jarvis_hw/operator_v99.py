"""Operator task cards and bound unconfirmed location drafts; no write to inventory."""
import html
from . import operational_tasks_v95 as tasks, portfolio_event_v90 as event, event_commit_v93 as commit
from .transfer import encoded
from .workflow import digest

def build(specs):
    report=tasks.build(specs);cards=[]
    for t in report['tasks']:
        cards.append(dict(task=t,token=digest(encoded([report['portfolio_sha256'],t])),can_prepare_location=report['complete'] and t['kind'] in ('assign_location','locate_pending_order')))
    return dict(schema='jarvis-operator-v99',complete=report['complete'],portfolio_sha256=report['portfolio_sha256'],issues=report['issues'],cards=cards,remote_actions=False)

def prepare_location(specs,token,*,location,event_id,evidence):
    panel=build(specs)
    choices=[c for c in panel['cards'] if c['token']==token and c['can_prepare_location']]
    if len(choices)!=1:raise ValueError('Stale or unsupported task')
    t=choices[0]['task']
    from .portfolio_sources_v87 import load
    day=load(specs)[0]['report']['as_of']
    draft=event.prepare(specs,t['collection'],dict(type='storage',event_id=event_id,skus=[t['sku']],location=location,on=day,evidence=evidence,confirmed=False))
    _,sha=commit.preview_token(specs,draft) # validate but no commit
    return dict(draft=draft,preview_sha256=sha,applied=False)

def render(panel):
    e=lambda x:html.escape(str(x),quote=True)
    return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>JARVIS V99</title><h1>Zadania operatora</h1><p>'+('Źródła zgodne' if panel['complete'] else 'Zablokowane: niepełne dane')+'</p>'+''.join('<article><h2>'+e(c['task']['kind'])+'</h2><p>'+e(c['task']['collection'])+' / '+e(c['task']['sku'])+'</p><p>'+('Można przygotować lokalizację, identyfikator zadania: '+e(c['token']) if c['can_prepare_location'] else 'Wymaga ręcznej kontroli')+'</p></article>' for c in panel['cards'])+'</html>'
