"""Consolidate event-date monthly management figures; no tax/bank claims."""
from decimal import Decimal
from collections import defaultdict
from .portfolio_sources_v87 import validate
FIELDS='gross refund fees fee_credit shipping packing other sold_cost returned_cost purchases result'.split()


def consolidate(sources):
    end=validate(sources); by_month=defaultdict(list); per=[]
    for s in sources:
        r=s['report']; rows=r['monthly'];key=s['id']
        if sum(Decimal(x['result_eur']) for x in rows)!=Decimal(r['recorded_profit_before_tax_eur']):raise ValueError('Collection monthly mismatch')
        for m in rows:by_month[m['month']].append((key,m))
        per.append(dict(collection=key,profit_eur=r['recorded_profit_before_tax_eur'],remaining_cost_eur=r['remaining_inventory_cost_eur'],purchases_eur=f"{sum(Decimal(x['purchases_eur']) for x in rows):.2f}"))
    months=[]
    for month,entries in sorted(by_month.items()):
        totals={k:sum(Decimal(x[k+'_eur']) for _,x in entries) for k in FIELDS}
        if totals['result']!=totals['gross']-totals['refund']-totals['fees']+totals['fee_credit']-totals['shipping']-totals['packing']-totals['other']-totals['sold_cost']+totals['returned_cost']:raise ValueError('Monthly formula mismatch')
        months.append(dict(month=month,**{k+'_eur':f'{v:.2f}' for k,v in totals.items()},sales_count=sum(x['sales_count'] for _,x in entries),coverage=[dict(collection=k,start=x['start'],end=x['end'],partial_month=x['partial_month']) for k,x in entries],partial_coverage=len(entries)!=len(sources) or any(x['partial_month'] for _,x in entries)))
    profit=sum(Decimal(x['profit_eur']) for x in per);cost=sum(Decimal(x['remaining_cost_eur']) for x in per);purchases=sum(Decimal(x['purchases_eur']) for x in per)
    if sum(Decimal(x['result_eur']) for x in months)!=profit or sum(Decimal(x['sold_cost_eur'])-Decimal(x['returned_cost_eur']) for x in months)+cost!=purchases:raise ValueError('Portfolio cost reconciliation failed')
    return dict(as_of=end,collections=per,monthly=months,recorded_profit_before_tax_eur=f'{profit:.2f}',remaining_inventory_cost_eur=f'{cost:.2f}',purchases_eur=f'{purchases:.2f}',bank_reconciled=False,tax_report=False)
