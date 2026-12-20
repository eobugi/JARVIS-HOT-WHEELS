"""Record an already completed cancellation before dispatch, never initiate a refund."""
from .listing_register_v77 import fields, identifier, note, confirmed
from app.search import iso

def record(stock, corrections, event):
    fields(event,'type event_id line_id new_sku on evidence confirmed possession_confirmed cancellation_confirmed')
    confirmed(event); iso(event['on']); note(event['evidence'])
    for k in ('event_id','line_id','new_sku'): identifier(event[k])
    if event['possession_confirmed'] is not True or event['cancellation_confirmed'] is not True:
        raise ValueError('Completed cancellation and retained physical possession required')
    db=stock.db
    if db.execute('SELECT 1 FROM dispatch WHERE line_id=?',(event['line_id'],)).fetchone():
        raise ValueError('Already dispatched; use physical return')
    # V24 verifies the full recorded refund and creates a fresh SKU with no photos.
    corrections.returned(event['event_id'],event['line_id'],event['new_sku'],event['on'],event['evidence'],'CONFIRM_POSSESSION_FULL_REFUND')
    with db:
        db.execute("UPDATE stock_events SET kind='cancellation' WHERE event_id=?",(event['event_id'],))
    return dict(line_id=event['line_id'],new_sku=event['new_sku'],on=event['on'])
