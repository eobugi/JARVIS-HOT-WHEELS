"""EBAY39: event-date local management report, not tax accounting."""
from .search import iso
from .stock import eur

def report(db,start,end):
    if iso(start)>iso(end):raise ValueError('Odwrócony zakres dat')
    args=(start,end)
    n,g,f,s,p,o,c=db.execute('''SELECT COUNT(*),COALESCE(SUM(gross),0),COALESCE(SUM(fees),0),COALESCE(SUM(shipping),0),COALESCE(SUM(packing),0),COALESCE(SUM(other),0),COALESCE(SUM(u.cost),0) FROM sales JOIN units u USING(sku) WHERE sold_on BETWEEN ? AND ?''',args).fetchone()
    r,fc,ao=db.execute('SELECT COALESCE(SUM(refund),0),COALESCE(SUM(fee_credit),0),COALESCE(SUM(other),0) FROM adjustments WHERE event_on BETWEEN ? AND ?',args).fetchone()
    rc=db.execute('SELECT COALESCE(SUM(cost),0) FROM stock_returns WHERE event_on BETWEEN ? AND ?',args).fetchone()[0]
    purchases=db.execute('SELECT COALESCE(SUM(total),0) FROM purchases WHERE purchased_on BETWEEN ? AND ?',args).fetchone()[0]
    values=dict(gross=g,refund=r,fees=f,fee_credit=fc,shipping=s,packing=p,other=o+ao,sold_cost=c,returned_cost=rc,purchases=purchases,result=g-r-f+fc-s-p-o-ao-c+rc)
    return dict(start=start,end=end,sales_count=n,**{k+'_eur':eur(v) for k,v in values.items()},warning='Raport zarządczy według dat zdarzeń, nie deklaracja podatkowa. Zakupy pokazane osobno; koszt sprzedanych sztuk rozliczony w wyniku. Nie oznacza wypłat bankowych.')
