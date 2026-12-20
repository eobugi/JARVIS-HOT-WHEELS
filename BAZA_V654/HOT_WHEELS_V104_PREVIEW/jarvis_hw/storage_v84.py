"""Confirmed storage events using existing V24 location API; deterministic current view."""
from .listing_register_v77 import fields,identifier,note,confirmed
from app.search import iso

def record(locations,event):
    fields(event,'type event_id skus location on evidence confirmed');confirmed(event);identifier(event['event_id']);note(event['evidence']);iso(event['on'])
    if not isinstance(event['skus'],list):raise ValueError('SKU list required')
    for sku in event['skus']:identifier(sku)
    locations.assign(event['skus'],event['location'],True)
    return dict(skus=sorted(event['skus']),location=event['location'],on=event['on'])

def view(locations,dispatch):
    active=locations.rows();pending=[r for r in dispatch.rows() if r['status']=='pending']
    return dict(active=active,pick_queue=pending,unlocated_active=sum(not r['location'] for r in active),unlocated_pending=sum(not r['location'] for r in pending))
