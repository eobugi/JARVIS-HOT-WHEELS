"""Prioritized research work from provenance envelopes and explicit decisions."""
from .sales_provenance_v156 import approved_packet
from .research_gaps_v63 import gaps
from .transfer import encoded
from .workflow import digest


def packets(lot,inputs):
    if not isinstance(inputs,list) or len(inputs)>100:raise ValueError('Invalid evidence set')
    out=[];seen=set()
    for x in inputs:
        if set(x)!={'envelope','accepted','confirmation'}:raise ValueError('Invalid evidence decision')
        p=x['envelope'];h=p['raw_sha256']
        if h in seen:raise ValueError('Repeated original CSV')
        seen.add(h);out.append(approved_packet(lot,p,x['accepted'],x['confirmation']))
    return out

def queue(lot,inputs,as_of,*,max_age=90,min_sales=3):
    p=packets(lot,inputs);g=gaps(lot,p,as_of,max_age=max_age,min_sales=min_sales)
    tasks=[]
    for t in g['identity_tasks']:
        if t['missing_sales']:
            tasks.append(dict(t,query='Hot Wheels '+t['model']+' '+t['code'],source='eBay DE Produktrecherche',check='Dokladny wariant, stan, rzeczywista cena, data, dostawa; bez cen ofert aktywnych'))
    return dict(schema='jarvis-research-queue-v157',inputs_sha256=digest(encoded(inputs)),coverage=g['coverage'],tasks=tasks,pending_regions=g['pending_regions'],unidentified_quantity=g['unidentified_quantity'],source_authenticated=False,automatic_fetch=False)
