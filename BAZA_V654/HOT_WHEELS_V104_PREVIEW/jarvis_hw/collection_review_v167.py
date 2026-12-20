"""Freeze immediately during valuation-only review, using the existing guarded workflow."""
from .capture_review_v155 import session
from .valuation_snapshot_v160 import freeze
from .analysis_store_v165 import put
from .sold_evidence_v59 import validate_lot
from .monitor_config_v140 import private_dir


def run(cfg,state_dir,root,lot,*,clock,ask,show):
    private_dir(root);validate_lot(lot)
    if type(lot['declared_quantity']) is not int:raise ValueError('Explicit quantity required')
    saved=[]
    def save(review):
        qty=review['evidence']['review']['quantity']
        if qty!=lot['declared_quantity']:raise ValueError('Quantity mismatch')
        show({'kolekcja_sztuki':qty,'zdjecie_niezweryfikowane':True,'wysylka':False})
        if ask('Potwierdz powiazanie kolekcji z aukcja: ZAPISZ lub STOP: ')!='ZAPISZ':return
        s=freeze(cfg,state_dir,review,lot,clock(),lot_confirmed=True)
        saved.append(put(root,'snapshot',s))
    result=session(cfg,state_dir,None,clock=clock,ask=ask,show=show,valuation_only=True,save_approval=save)
    return dict(state='saved' if saved else 'cancelled',snapshot=saved[0] if saved else None,review_state=result['state'],live_actions=False)
