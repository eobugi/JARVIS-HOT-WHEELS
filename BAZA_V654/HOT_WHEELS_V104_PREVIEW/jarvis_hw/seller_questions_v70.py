"""Draft German seller questions from current gaps, never send a message."""
from .lot_session_v67 import validate
from .workflow import digest
from .transfer import encoded
from app.collection_finder import seller_questions

def draft(session,*,ask_pickup=False):
    if type(ask_pickup) is not bool:raise ValueError('Explicit pickup choice')
    validate(session);i=session['inputs'];checks=i['seller_checks'];g=session['report']['gaps']
    quantity=checks['quantity_confirmed'];condition=checks['condition_confirmed'];photos=checks['photos_complete'] and not g['pending_regions'] and not g['unidentified_quantity'];transport=checks['transport_confirmed']
    extras=[]
    if not checks['availability_confirmed']:extras.append('Ist die Sammlung noch verfügbar?')
    if not checks['whole_lot_price_confirmed']:extras.append('Gilt der angegebene Preis für die gesamte Sammlung?')
    if g['pending_regions']:extras.append('Könnten Sie bitte die Modellbezeichnungen und Mattel-Produktcodes auf den unklaren Verpackungen fotografieren?')
    if all((quantity,condition,photos,transport)) and not ask_pickup:
        base='Guten Tag,\n\nich interessiere mich für Ihre Hot-Wheels-Sammlung und hätte noch ein paar Fragen:\n\n' if extras else ''
        message=base+'\n'.join(extras)+'\n\nVielen Dank im Voraus.\nViele Grüße\nAdam' if extras else ''
    else:
        message=seller_questions(quantity,condition,photos,transport,ask_pickup)
        if extras:message=message.replace('\n\nVielen Dank im Voraus.', '\n'+'\n'.join(extras)+'\n\nVielen Dank im Voraus.')
    return dict(schema='jarvis-seller-draft-v70',session_sha256=digest(encoded(session)),listing_id=session['listing_id'],language='de',message=message,needs_review=bool(message),sent=False,source_verified=False)
