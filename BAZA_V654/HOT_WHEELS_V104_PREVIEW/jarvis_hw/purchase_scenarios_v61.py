"""Transparent partial lot purchase scenarios based on individual documented sales."""
from decimal import Decimal,ROUND_FLOOR
from .price_coverage_v60 import coverage
from .sold_evidence_v59 import LEGACY
from app.profit import Costs,evaluate,dec,count

def plan(lot,packets,as_of,costs,scenarios,*,max_age=90,min_sales=3):
    cov=coverage(lot,packets,as_of,max_age=max_age,min_sales=min_sales)
    return _plan_with_coverage(lot,cov,costs,scenarios)

def _plan_with_coverage(lot,cov,costs,scenarios):
    c=Costs(**costs);out=[]
    if not isinstance(scenarios,list) or not 1<=len(scenarios)<=10:raise ValueError('Invalid scenarios')
    names=set()
    for s in scenarios:
        if not isinstance(s,dict) or set(s)!={'name','basis','sell_percent','discount_percent','days'} or s['basis'] not in ('low','median','high') or not isinstance(s['name'],str) or not s['name'].strip() or s['name'] in names:raise ValueError('Invalid scenario')
        names.add(s['name']);sell,discount=dec(s['sell_percent']),dec(s['discount_percent']);count(s['days'])
        if sell>100 or discount>100:raise ValueError('Percent outside range')
        amounts=sorted(Decimal(r['observed_item_eur'][s['basis']]) for r in cov['rows'] if r['observed_item_eur'] is not None)
        n=int((Decimal(len(amounts))*sell/100).to_integral_value(rounding=ROUND_FLOOR))
        # Round modeled revenue down to cents, never up after a haircut.
        gross=[(v*(100-discount)/100).quantize(Decimal('.01'),rounding=ROUND_FLOOR) for v in amounts[:n]]
        calc=evaluate(c,gross,s['days']);ceiling=calc.pop('max_purchase_eur');calc.pop('target_possible_even_free')
        out.append(dict(assumptions=s,assumed_sold=n,unsold_or_unpriced=lot['declared_quantity']-n,forecast={k:str(v) if isinstance(v,Decimal) else v for k,v in calc.items()},partial_scenario_ceiling_eur=str(ceiling) if n and ceiling is not None else None))
    return dict(schema='jarvis-lot-purchase-scenarios-v61',coverage=cov,scenarios=out,full_purchase_approval=False,pricing_approved=False,source_verified=False,unsold_value_assumed_eur='0.00',shipping_revenue_assumed_eur='0.00',one_order_per_car=True)

def main():
    import argparse,json
    from .workflow import read_input
    from .transfer import write_new,verify_packet
    from .quality_v57 import audit
    from .review_bridge_v58 import build
    from .sold_evidence_v59 import prepare
    p=argparse.ArgumentParser(description='Offline PREVIEW V57-V61; no automatic sales or approvals')
    sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('quality');a.add_argument('ocr_packet');a.add_argument('--out',required=True)
    a=sub.add_parser('review');a.add_argument('saved_scan');a.add_argument('--catalog',required=True);a.add_argument('--out',required=True)
    a=sub.add_parser('sold');a.add_argument('lot');a.add_argument('csv');a.add_argument('--as-of',required=True);a.add_argument('--human-reviewed',action='store_true');a.add_argument('--out',required=True)
    for cmd in ('coverage','scenarios'):
        a=sub.add_parser(cmd);a.add_argument('lot');a.add_argument('--packet',action='append',default=[]);a.add_argument('--as-of',required=True);a.add_argument('--max-age',type=int,default=90);a.add_argument('--min-sales',type=int,default=3);a.add_argument('--out',required=True)
        if cmd=='scenarios':a.add_argument('--costs',required=True);a.add_argument('--scenarios',required=True)
    a=p.parse_args();load=lambda path:json.loads(read_input(path))
    if a.cmd=='quality':r=audit(verify_packet(load(a.ocr_packet)))
    elif a.cmd=='review':
        print(json.dumps(build(a.saved_scan,a.catalog,a.out),ensure_ascii=False));return
    elif a.cmd=='sold':r=prepare(load(a.lot),read_input(a.csv).decode('utf-8-sig'),a.as_of,reviewed=a.human_reviewed)
    else:
        args=(load(a.lot),[load(x) for x in a.packet],a.as_of);kwargs=dict(max_age=a.max_age,min_sales=a.min_sales)
        r=coverage(*args,**kwargs) if a.cmd=='coverage' else plan(*args,load(a.costs),load(a.scenarios),**kwargs)
    write_new(a.out,r);print(a.out)
if __name__=='__main__':main()
