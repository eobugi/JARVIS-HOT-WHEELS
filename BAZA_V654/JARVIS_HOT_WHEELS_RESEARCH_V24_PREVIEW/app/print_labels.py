"""EBAY37: printable labels for physical inventory, no edits."""
from html import escape

def render(locations,skus):
    if not isinstance(skus,list) or not 1<=len(skus)<=1000 or len(skus)!=len(set(skus)):raise ValueError('Wybierz od 1 do 1000 unikalnych SKU')
    rows={r['sku']:r for r in locations.rows()}
    if any(s not in rows for s in skus):raise ValueError('Sztuka nie znajduje się w aktywnym magazynie')
    return '<div class="labelsheet">'+''.join('<article class="stocklabel"><strong>'+escape(s)+'</strong><div>'+escape(rows[s]['name'])+'</div><small>'+escape(rows[s]['location'] or 'Bez miejsca')+' | '+escape(rows[s]['lot_id'])+'</small></article>' for s in skus)+'</div>'
