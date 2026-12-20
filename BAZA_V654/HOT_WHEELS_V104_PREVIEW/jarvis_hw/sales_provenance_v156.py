"""Local provenance envelope for reviewed individual sale rows; not source authentication."""
import base64,binascii
from .sales_intake_v62 import stage,accept
from .transfer import encoded
from .workflow import digest
from .auction_watch_v119 import timestamp
from .sold_evidence_v59 import iso

SOURCES={'ebay_de_product_research':'manual_product_research','authorized_ebay_de_export':'authorized_export'}

def prepare(lot,raw,as_of,source,captured_at,*,reviewed=False):
    if reviewed is not True or source not in SOURCES:raise ValueError('Explicit source review required')
    if not isinstance(raw,bytes) or not 1<=len(raw)<=300000:raise ValueError('Invalid CSV bytes')
    if timestamp(captured_at).date()>iso(as_of):raise ValueError('Future source capture')
    p=stage(lot,raw.decode('utf-8-sig'),as_of)
    if any(r['row']['kind']=='sold' and r['row']['evidence']!=SOURCES[source] for r in p['rows']):raise ValueError('Source claim mismatch')
    return dict(schema='jarvis-sales-provenance-v156',source=source,captured_at=captured_at,raw_sha256=digest(raw),raw_b64=base64.b64encode(raw).decode('ascii'),stage=p,operator_source_claim=True,source_authenticated=False)

def verify(lot,p):
    try:raw=base64.b64decode(p['raw_b64'],validate=True)
    except (ValueError,TypeError,binascii.Error,KeyError) as e:raise ValueError('Invalid source envelope') from e
    if p!=prepare(lot,raw,p['stage']['as_of'],p['source'],p['captured_at'],reviewed=True):raise ValueError('Changed source envelope')
    return p['stage']

def approved_packet(lot,p,ids,confirmation):
    s=verify(lot,p)
    decision={'stage_sha256':digest(encoded(s)),'accepted':ids}
    code=digest(encoded({'source_sha256':digest(encoded(p)),'decision':decision}))
    if confirmation!='ACCEPT '+code:raise ValueError('Exact sale review required')
    return accept(lot,s,decision,human_reviewed=True)

def approval_code(lot,p,ids):
    s=verify(lot,p)
    decision={'stage_sha256':digest(encoded(s)),'accepted':ids}
    # Validate selection before preview.
    accept(lot,s,decision,human_reviewed=True)
    return digest(encoded({'source_sha256':digest(encoded(p)),'decision':decision}))
