"""Actual collection-level results. Current physical stock, all recorded events."""
from .stock import eur

def rows(db):
    out=[]
    for lot,source,day,total in db.execute('SELECT * FROM purchases ORDER BY purchased_on,lot_id'):
        units=db.execute('SELECT status,COUNT(*),COALESCE(SUM(cost),0) FROM units WHERE lot_id=? GROUP BY status',(lot,)).fetchall()
        active=sum(n for s,n,c in units if s!='sold'); remaining=sum(c for s,n,c in units if s!='sold')
        n,g,fees,ship,pack,other,cost=db.execute('''SELECT COUNT(*),COALESCE(SUM(gross),0),COALESCE(SUM(fees),0),COALESCE(SUM(shipping),0),COALESCE(SUM(packing),0),COALESCE(SUM(other),0),COALESCE(SUM(u.cost),0) FROM sales JOIN units u USING(sku) WHERE lot_id=?''',(lot,)).fetchone()
        refunds,credits,extra=db.execute('''SELECT COALESCE(SUM(a.refund),0),COALESCE(SUM(a.fee_credit),0),COALESCE(SUM(a.other),0) FROM adjustments a JOIN sales s USING(line_id) JOIN units u USING(sku) WHERE lot_id=?''',(lot,)).fetchone()
        returned=db.execute('SELECT COALESCE(SUM(r.cost),0) FROM stock_returns r JOIN sales s USING(line_id) JOIN units u USING(sku) WHERE lot_id=?',(lot,)).fetchone()[0]
        net=g-refunds-fees+credits-ship-pack-other-extra
        out.append(dict(lot_id=lot,source=source,purchased_on=day,sales_count=n,active=active,**{k+'_eur':eur(v) for k,v in dict(purchase=total,remaining_cost=remaining,net_sales=net,realized_profit=net-cost+returned,cash_recovery=net-total,unrecovered=max(0,total-net),allocation_gap=total-remaining-cost+returned).items()}))
    return out
