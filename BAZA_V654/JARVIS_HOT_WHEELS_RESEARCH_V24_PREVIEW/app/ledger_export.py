"""Local event-level CSV; amounts are signed, not tax or bank records."""
import csv,io
from .search import iso
from .stock import eur

def rows(db,start,end):
    if iso(start)>iso(end):raise ValueError('Odwrócony zakres dat')
    args=(start,end); out=[]
    for day,ident,sku,lot,g,f,s,p,o,c in db.execute('''SELECT sold_on,line_id,sku,lot_id,gross,fees,shipping,packing,other,cost FROM sales JOIN units USING(sku) WHERE sold_on BETWEEN ? AND ?''',args):
        out.append((day,'sale',ident,sku,lot,g,-f,-s,-p,-o,-c,0,g-f-s-p-o-c))
    for day,ident,sku,lot,r,f,o in db.execute('''SELECT event_on,adjustment_id,sku,lot_id,refund,fee_credit,a.other FROM adjustments a JOIN sales USING(line_id) JOIN units USING(sku) WHERE event_on BETWEEN ? AND ?''',args):
        out.append((day,'adjustment',ident,sku,lot,-r,f,0,0,-o,0,0,-r+f-o))
    for day,ident,sku,lot,c in db.execute('''SELECT event_on,line_id,s.sku,u.lot_id,r.cost FROM stock_returns r JOIN sales s USING(line_id) JOIN units u ON u.sku=s.sku WHERE event_on BETWEEN ? AND ?''',args):
        out.append((day,'return',ident,sku,lot,0,0,0,0,0,c,0,c))
    for day,ident,c in db.execute('SELECT purchased_on,lot_id,total FROM purchases WHERE purchased_on BETWEEN ? AND ?',args):
        out.append((day,'purchase',ident,'',ident,0,0,0,0,0,0,-c,0))
    return sorted(out)

def safe(s):
    # Guard spreadsheet formula injection in external identifiers, including leading control/space.
    return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s

def export(db,start,end,trial=False):
    f=io.StringIO(newline='');w=csv.writer(f,delimiter=';');w.writerow(('mode','date','event','id','sku','lot_id','gross_net_eur','fees_net_eur','shipping_eur','packing_eur','other_eur','cost_net_eur','purchase_separate_eur','result_eur'))
    for r in rows(db,start,end):w.writerow(['TRIAL' if trial else 'LOCAL',*map(safe,r[:5]),*(eur(x) for x in r[5:])])
    return f.getvalue().encode('utf-8-sig')
