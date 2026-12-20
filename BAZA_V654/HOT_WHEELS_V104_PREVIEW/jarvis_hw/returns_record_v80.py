"""Separate financial adjustments from confirmed physical returns using V24 history."""
from .listing_register_v77 import fields,identifier,note,confirmed
from app.search import iso
from app.stock import cents

def record(stock,monitor,corrections,event):
    confirmed(event);iso(event['on']);note(event['evidence']);identifier(event['line_id']);identifier(event['event_id'])
    if event['type']=='adjustment':
        fields(event,'type event_id line_id on evidence confirmed refund fee_credit other')
        if not any(cents(event[k]) for k in ('refund','fee_credit','other')):raise ValueError('Empty financial adjustment')
        monitor.adjustment(event['event_id'],event['line_id'],event['on'],event['evidence'],event['refund'],event['fee_credit'],event['other'])
    elif event['type']=='return':
        fields(event,'type event_id line_id new_sku on evidence confirmed possession_confirmed');identifier(event['new_sku'])
        if event['possession_confirmed'] is not True:raise ValueError('Physical possession must be confirmed')
        sent=stock.db.execute('SELECT sent_on FROM dispatch WHERE line_id=?',(event['line_id'],)).fetchone()
        if not sent or sent[0]>event['on']:raise ValueError('Return requires recorded dispatch; cancellation not implemented')
        corrections.returned(event['event_id'],event['line_id'],event['new_sku'],event['on'],event['evidence'],'CONFIRM_POSSESSION_FULL_REFUND')
    else:raise ValueError('Unknown return event')
