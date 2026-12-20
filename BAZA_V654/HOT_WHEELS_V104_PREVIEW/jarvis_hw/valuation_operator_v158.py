"""Read-only valuation bound to latest scheduled capture, not a bidding decision."""
from .capture_approval_v151 import verify
from .capture_review_v155 import verify_review
from .auction_lot_link_v153 import bind
from .auction_valuation_v154 import estimate
from .research_queue_v157 import packets,queue
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest


def report(cfg,directory,approval,lot,inputs,now,costs,scenarios,*,lot_confirmed=False,max_age=90,min_sales=3):
    # Revalidate the exact current capture and existing review; does not send an alarm.
    if approval.get('schema')=='jarvis-capture-review-v155':ev=verify_review(cfg,directory,approval,now)
    else:ev,_=verify(cfg,directory,approval,now,'SEND '+approval['approval_code'])
    link=bind(ev,lot,now,confirmed=lot_confirmed)
    p=packets(lot,inputs)
    result=estimate(link,ev,lot,p,now,costs,scenarios,max_age=max_age,min_sales=min_sales)
    research=queue(lot,inputs,timestamp(now).date().isoformat(),max_age=max_age,min_sales=min_sales)
    return dict(schema='jarvis-valuation-operator-v158',mode=approval['selection']['mode'],capture_sha256=approval['selection']['capture_sha256'],evidence_sha256=digest(encoded(inputs)),valuation=result,research=research,notice='Scenariusz czesciowy; ceny deklarowane przez operatora, zrodlo nie uwierzytelnione. Nie jest zgoda na zakup.',push=False,bid=False)
