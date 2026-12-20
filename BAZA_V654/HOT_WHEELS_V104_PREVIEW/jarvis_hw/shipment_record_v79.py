"""Local dispatch confirmation, only for lines of one recorded order."""
from .listing_register_v77 import fields,identifier,note,confirmed
from app.search import iso

def record(dispatch,event,orders,packages):
    fields(event,'type package_id order_id lines on evidence confirmed');confirmed(event);key=identifier(event['package_id']);order=identifier(event['order_id']);note(event['evidence']);iso(event['on'])
    lines=event['lines']
    if key in packages or order not in orders or not isinstance(lines,list) or not lines or any(not isinstance(x,str) for x in lines) or len(set(lines))!=len(lines) or not set(lines)<=set(orders[order]['lines']):raise ValueError('Invalid or duplicate package')
    # V24 considers zero gross fully refunded; only a positive-gross line can be shipped here.
    if len(lines)==1:dispatch.mark_sent(lines[0],event['on'],True)
    else:dispatch.mark_package(key,lines,event['on'],True)
    packages[key]=dict(package_id=key,order_id=order,lines=sorted(lines),on=event['on'],evidence=event['evidence'])
