"""Read-only operational task queue; incomplete portfolios never publish aggregate money."""
from collections import Counter
import html
from pathlib import Path
from . import portfolio_sources_v87 as src, portfolio_stock_v88 as stock, portfolio_finance_v89 as finance
from .listing_register_v77 import fields,identifier
from .transfer import write_new
from .workflow import digest


def build(specs):
    if not isinstance(specs,list) or not 1<=len(specs)<=50: raise ValueError('Select 1 to 50 sources')
    ids=set();valid=[];issues=[]
    for spec in specs:
        fields(spec,'id receipt batch operations'); key=identifier(spec['id'])
        if key in ids: raise ValueError('Duplicate collection label')
        ids.add(key)
        missing=[k for k in ('receipt','batch','operations') if not Path(spec[k]).is_dir() or Path(spec[k]).is_symlink()]
        if missing: issues.append(dict(collection=key,kind='missing_source',fields=missing));continue
        try: valid.extend(src.load([spec]))
        except Exception as e:
            # External snapshot parsers can raise SQLite/image errors. No totals from failed sources.
            issues.append(dict(collection=key,kind='invalid_source',detail=type(e).__name__))
    if not issues:
        try: valid=src.load(specs)
        except Exception as e: issues.append(dict(collection='PORTFOLIO',kind='inconsistent_sources',detail=type(e).__name__))
    tasks=[]
    for s in valid:
        key=s['id'];r=s['report']
        for row in r['storage']['active']:
            if not row['location']: tasks.append(dict(collection=key,sku=row['sku'],kind='assign_location',priority=2))
            if row['status']=='stock': tasks.append(dict(collection=key,sku=row['sku'],kind='review_for_listing',priority=3))
            elif row['status']=='draft': tasks.append(dict(collection=key,sku=row['sku'],kind='review_draft_for_listing',priority=3))
        for row in r['dispatch']:
            if row['status']=='hold': tasks.append(dict(collection=key,sku=row['sku'],line_id=row['line_id'],kind='resolve_shipping_hold',priority=0))
            elif row['status']=='pending': tasks.append(dict(collection=key,sku=row['sku'],line_id=row['line_id'],kind='pick_and_pack' if row['location'] else 'locate_pending_order',priority=1))
    tasks.sort(key=lambda t:(t['priority'],t['collection'],t['sku'],t['kind']))
    complete=not issues
    return dict(schema='jarvis-operational-tasks-v95',complete=complete,tasks_provisional=not complete,source_count=len(specs),verified_count=len(valid),issues=issues,tasks=tasks,task_counts=dict(sorted(Counter(t['kind'] for t in tasks).items())),portfolio_sha256=src.binding(valid) if complete else None,finance=finance.consolidate(valid) if complete else None,stock=stock.view(valid) if complete else None,remote_actions=False,warning='Local declared records only; incomplete or conflicting sources block financial and stock totals.')


def render(report):
    e=lambda v:html.escape(str(v),quote=True)
    return ('<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>JARVIS V95</title><style>body{font:16px system-ui;max-width:900px;margin:auto;padding:1rem}li{margin:.5rem 0}</style><h1>Zadania operacyjne</h1><p>'+('Źródła zgodne' if report['complete'] else 'Brak kompletności. Zadania tymczasowe, nie wykonywać przed wyjaśnieniem. Sumy finansowe i magazynowe zablokowane.')+'</p><h2>Problemy</h2><ul>'+''.join('<li>'+e(x)+'</li>' for x in report['issues'])+'</ul><h2>Do wykonania lokalnie</h2><ol>'+''.join('<li>'+e(x)+'</li>' for x in report['tasks'])+'</ol><p>'+e(report['warning'])+'</p></html>')


def export(specs,out):
    r=build(specs);out=Path(out);out.mkdir(mode=0o700)
    write_new(out/'tasks.json',r)
    with (out/'tasks.html').open('x',encoding='utf-8') as f:f.write(render(r))
    write_new(out/'manifest.json',{n:digest((out/n).read_bytes()) for n in ('tasks.json','tasks.html')});return r
