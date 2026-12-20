"""Interactive review of a saved capture; never fetch or send implicitly."""
import base64
from .capture_audit_v148 import audit
from .capture_diff_v146 import compare
from .capture_select_v150 import select
from .capture_approval_v151 import prepare
from .capture_delivery_v152 import send_reviewed
from .listing_review_v135 import candidates, review
from .reviewed_auction_v130 import verify as verify_evidence


def reviewed_selection(cfg,directory,selection,quantity,now,*,confirmed=False):
    fresh,record=select(cfg,directory,selection['listing_id'],now)
    if fresh!=selection or confirmed is not True:raise ValueError('Current manual review required')
    ev=review(base64.b64decode(record['raw_b64'],validate=True),record['captured_at'],selection['listing_id'],quantity,now,confirmed=True)
    return dict(schema='jarvis-capture-review-v155',selection=selection,evidence=ev)


def verify_review(cfg,directory,record,now):
    ev=record['evidence'];sel=record['selection']
    if record!=reviewed_selection(cfg,directory,sel,ev['review']['quantity'],ev['as_of'],confirmed=True):raise ValueError('Review changed')
    current,_=select(cfg,directory,sel['listing_id'],now)
    if current!=sel:raise ValueError('Capture changed')
    verify_evidence(ev,now);return ev


def session(cfg, directory, alarm_dir, *, clock, ask, show, transport=None, env=None, allow_send=False, save_approval=None, valuation_only=False):
    a=audit(cfg,directory)
    if not a['ok'] or a['stopped'] or a['unresolved'] or not a['records']:
        raise ValueError('No healthy current capture')
    view=compare(cfg,a['records'][-1],clock())
    show({'tryb':view['mode'],'oferty':[r for r in view['rows'] if r['review_candidate']], 'nie_ceny_sprzedazy':True})
    listing=ask('ID aukcji lub STOP: ')
    if listing=='STOP': return {'state':'cancelled'}
    sel,record=select(cfg,directory,listing,clock())
    raw=base64.b64decode(record['raw_b64'],validate=True)
    show({'wybor':sel,'szczegoly':[r for r in candidates(raw,record['captured_at'],clock()) if r['id']==listing]})
    qty=ask('Sprawdzona liczba samochodow lub STOP: ')
    if qty=='STOP':return {'state':'cancelled'}
    if not qty.isascii() or not qty.isdecimal() or len(qty)>6:raise ValueError('Invalid quantity')
    if ask('Potwierdz aktywnosc, cene, koszt dostawy do Ciebie, termin i liczbe aut: SPRAWDZONE lub STOP: ')!='SPRAWDZONE':return {'state':'cancelled'}
    if valuation_only is True:
        if allow_send is True:raise ValueError('Valuation and sending are separate')
        evidence=reviewed_selection(cfg,directory,sel,int(qty),clock(),confirmed=True)
        show({'przeglad_do_wyceny':evidence['evidence']['review'],'mozliwa_wysylka':False})
        if save_approval is not None:save_approval(evidence)
        return {'state':'preview_only','sent':False}
    approval=prepare(cfg,directory,sel,int(qty),clock(),confirmed=True)
    show({'alarm_testowy':approval['permit'],'kod':approval['approval_code'],'mozliwa_wysylka':allow_send is True and sel['mode']=='authorized_read'})
    if save_approval is not None:save_approval(approval)
    if allow_send is not True or sel['mode']!='authorized_read':return {'state':'preview_only','sent':False}
    if transport is None:raise ValueError('Explicit transport required')
    confirm=ask('SEND + pelny kod lub STOP: ')
    if confirm!='SEND '+approval['approval_code']:return {'state':'cancelled'}
    result=send_reviewed(cfg,directory,alarm_dir,approval,confirm,clock=clock,authorized=True,transport=transport,env=env)
    return {'state':result['state'],'acknowledged':False}
