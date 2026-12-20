"""Forecast based on manually reviewed V3 portfolio; no extrapolation of missing cars."""
from .research_portfolio import portfolio
from .profit import evaluate,Costs,count,dec,signed_round
from decimal import Decimal,ROUND_FLOOR


def plan(catalog,skus,blobs,as_of,confirmed,costs,days,sell_percent,discount_percent):
    r=portfolio(catalog,skus,blobs,as_of,confirmed)
    sell,discount=dec(sell_percent),dec(discount_percent)
    if sell>100 or discount>100:raise ValueError('Procent od 0 do 100')
    count(days)
    priced=sorted(Decimal(x['estimate']) for x in r['rows'] if x['estimate'] is not None)
    n=int((Decimal(len(priced))*sell/100).to_integral_value(rounding=ROUND_FLOOR))
    # Conservative selection: cheapest priced units first, do not assume price for unpriced ones.
    gross=[signed_round(v*(100-discount)/100) for v in priced[:n]]
    p=evaluate(costs,gross,days)
    return dict(coverage=r,forecast=p,assumed_sold=n,unpriced=r['total']-r['priced'],not_sold=r['total']-n,discount_percent=str(discount),sell_percent=str(sell),complete_value=r['complete'],verified=False,approved_for_pricing=False)
