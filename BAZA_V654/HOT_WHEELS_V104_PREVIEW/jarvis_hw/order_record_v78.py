"""Register a real multi-item order with explicit cent-exact allocation. No payment action."""
from .listing_register_v77 import fields,identifier,note,confirmed
from app.stock import cents
from app.search import iso
AMOUNTS='item_revenue buyer_shipping fees shipping packing other'.split()

def record(stock,monitor,event,orders):
    fields(event,'type order_id on evidence confirmed totals lines');confirmed(event);key=identifier(event['order_id']);note(event['evidence']);iso(event['on'])
    if key in orders:raise ValueError('Duplicate order')
    fields(event['totals'],' '.join(AMOUNTS));tot={k:cents(event['totals'][k]) for k in AMOUNTS}
    rows=event['lines']
    if not isinstance(rows,list) or not 1<=len(rows)<=1000:raise ValueError('Invalid order length')
    ids=set();skus=set();sums=dict.fromkeys(AMOUNTS,0)
    for r in rows:
        fields(r,'line_id sku listing_id '+' '.join(AMOUNTS));line=identifier(r['line_id']);sku=identifier(r['sku']);identifier(r['listing_id'])
        if line in ids or sku in skus:raise ValueError('Repeated SKU or line')
        ids.add(line);skus.add(sku)
        unit=stock.get(sku)
        if unit['status']!='listed' or unit['listing_id']!=r['listing_id'] or event['on']<unit['listed_on']:raise ValueError('Listing mismatch')
        if stock.db.execute('SELECT 1 FROM sales WHERE line_id=?',(line,)).fetchone():raise ValueError('Duplicate sale line')
        if cents(r['item_revenue'])+cents(r['buyer_shipping'])<=0:raise ValueError('Each sale line needs positive gross')
        for k in AMOUNTS:sums[k]+=cents(r[k])
    if sums!=tot or tot['item_revenue']<=0:raise ValueError('Allocations do not match actual order totals')
    for r in rows:monitor.sale(r['line_id'],r['sku'],event['on'],event['evidence'],*(r[k] for k in AMOUNTS),'RECORD_ACTUAL_SALE')
    orders[key]=dict(order_id=key,on=event['on'],lines=sorted(ids),totals=tot)
