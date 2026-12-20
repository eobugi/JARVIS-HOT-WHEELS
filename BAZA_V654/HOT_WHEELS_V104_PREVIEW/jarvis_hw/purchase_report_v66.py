"""Local decision report recomputed from evidence and explicit transport assumptions."""
import html,json,argparse
from .research_gaps_v63 import gaps
from .transport_v65 import compare
from .purchase_scenarios_v61 import plan
from .transfer import write_new,encoded
from .workflow import read_input,digest
from .sales_intake_v62 import stage,accept
from .sales_desk_v64 import render
from pathlib import Path

def build(lot,packets,as_of,costs,scenarios,options,*,max_age=90,min_sales=3):
    g=gaps(lot,packets,as_of,max_age=max_age,min_sales=min_sales); t=compare(options); cov=g['coverage']; results=[]
    from .sold_evidence_v59 import money
    if money(costs['inbound']) != 0:raise ValueError('Inbound must be zero; transport replaces it')
    for opt in t['options']:
        p=plan(lot,packets,as_of,dict(costs,inbound=opt['cash_eur']),scenarios,max_age=max_age,min_sales=min_sales)
        from decimal import Decimal
        for s in p['scenarios']:
            s['economic_profit_after_time_eur']=str(Decimal(s['forecast']['profit_before_tax_eur'])-Decimal(opt['time_eur']))
        results.append(dict(name=opt['assumptions']['name'],scenarios=p['scenarios']))
    blockers=['source_authenticity_unverified','physical_count_unconfirmed','transport_quotes_unverified']
    if g['unidentified_quantity'] or g['pending_regions']:blockers.append('identity_or_disposition_missing')
    if cov['unpriced']:blockers.append('sold_evidence_missing')
    if not cov['priced']:blockers.append('no_priced_units')
    return dict(schema='jarvis-purchase-report-v66',lot_sha256=digest(encoded(lot)),as_of=as_of,inputs_sha256=digest(encoded(dict(lot=lot,packets=packets,as_of=as_of,costs=costs,scenarios=scenarios,options=options,max_age=max_age,min_sales=min_sales))),gaps=g,transport=t,results=results,blockers=blockers,full_purchase_approval=False,pricing_approved=False)

def page(r):
    e=lambda v:html.escape(str(v),quote=True)
    c=r['gaps']['coverage']; out=['<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>JARVIS V66</title><style>body{font:16px system-ui;max-width:1000px;margin:2rem auto;padding:1rem}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #888;padding:.5rem;text-align:left}section{overflow:auto}</style><h1>Raport zakupu kolekcji</h1><p>Scenariusz warunkowy przed podatkiem. Brak automatycznej zgody na zakup lub wycenę.</p>',f'<p>Data: {e(r["as_of"])} | Deklarowane: {c["declared"]} | Z dowodami cen: {c["priced"]} | Bez cen: {c["unpriced"]}</p><h2>Braki i blokady</h2><ul>']
    for b in r['blockers']:out.append('<li>'+e(b)+'</li>')
    out.append('</ul><h2>Kolejka porównań</h2><ul>')
    for t in r['gaps']['identity_tasks']:out.append(f'<li>{e(t["model"])} {e(t["code"])} | brak porównań: {t["missing_sales"]} | {e(t["search_url"])}</li>')
    out.append('</ul><h2>Brakujące identyfikacje</h2><ul>')
    for t in r['gaps']['pending_regions']:out.append(f'<li>{e(t["id"])} | {e(t["model"])} | {e(", ".join(t["missing_fields"]))} | wymaga ręcznej decyzji</li>')
    out.append('</ul><h2>Założenia transportowe</h2><ul>')
    for t in r['transport']['options']:out.append(f'<li>{e(t["assumptions"]["name"])} | gotówka {e(t["cash_eur"])} EUR | czas {e(t["time_eur"])} EUR | {e(t["assumptions"]["note"])}</li>')
    out.append('</ul><h2>Transport i wyniki</h2><section><table><tr><th>Opcja</th><th>Scenariusz</th><th>Sprzedane</th><th>Zysk EUR</th><th>Zysk po koszcie czasu EUR</th><th>Warunkowy limit zakupu EUR</th></tr>')
    for x in r['results']:
        for s in x['scenarios']:out.append('<tr>'+''.join('<td>'+e(v)+'</td>' for v in (x['name'],s['assumptions']['name'],s['assumed_sold'],s['forecast']['profit_before_tax_eur'],s['economic_profit_after_time_eur'],s['partial_scenario_ceiling_eur'] if s['partial_scenario_ceiling_eur'] is not None else 'brak'))+'</tr>')
    out.append('</table></section><p>Limit dotyczy scenariusza gotówkowego; nie wyceny całej kolekcji. Wartość nieznanych aut i przychód z wysyłki przyjęto jako zero. Czas odbioru jest oddzielnym kosztem ekonomicznym.</p></html>');return '\n'.join(out)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('stage','desk','accept','gaps','report'):
        a=sub.add_parser(cmd);a.add_argument('lot');a.add_argument('--out',required=True)
        if cmd in ('stage','gaps','report'):a.add_argument('--as-of',required=True)
        if cmd=='stage':a.add_argument('--csv',required=True)
        if cmd in ('desk','accept'):a.add_argument('--stage',required=True)
        if cmd=='accept':a.add_argument('--decisions',required=True);a.add_argument('--human-reviewed',action='store_true')
        if cmd in ('gaps','report'):a.add_argument('--packet',action='append',default=[]);a.add_argument('--max-age',type=int,default=90);a.add_argument('--min-sales',type=int,default=3)
        if cmd=='report':
            for k in ('costs','scenarios','options'):a.add_argument('--'+k,required=True)
    a=p.parse_args();load=lambda p:json.loads(read_input(p)); l=load(a.lot)
    if a.cmd=='stage':r=stage(l,read_input(a.csv).decode('utf-8-sig'),a.as_of)
    elif a.cmd=='accept':r=accept(l,load(a.stage),load(a.decisions),human_reviewed=a.human_reviewed)
    elif a.cmd=='desk':
        with open(a.out,'x',encoding='utf-8') as f:f.write(render(l,load(a.stage)))
        return
    else:
        args=(l,[load(x) for x in a.packet],a.as_of);kw=dict(max_age=a.max_age,min_sales=a.min_sales)
        if a.cmd=='gaps':r=gaps(*args,**kw)
        else:
            r=build(*args,load(a.costs),load(a.scenarios),load(a.options),**kw);folder=Path(a.out);folder.mkdir();write_new(folder/'report.json',r)
            with open(folder/'report.html','x',encoding='utf-8') as f:f.write(page(r))
            write_new(folder/'manifest.json',{k:digest((folder/k).read_bytes()) for k in ('report.json','report.html')});return
    write_new(a.out,r)
if __name__=='__main__':main()
