"""Individual documented sales for V18 pre-purchase lots; offline, no fetching."""
import csv,io,sys
from datetime import date
from pathlib import Path
from .transfer import encoded
from .workflow import digest
LEGACY=Path(__file__).resolve().parents[2]/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW'
sys.path.insert(0,str(LEGACY))
from preview_v18.workflow import validate_lot
from app.unowned_lot import identity,LocalCatalog
from .sale_source_v279 import canonical_item
from .sale_variant_screen_v278 import screen
from app.profit import money
from app.search import iso
HEADER=('sku','url','title','sold_date','item_eur','shipping_eur','evidence','review_note')

def prepare(lot,text,as_of,*,reviewed=False):
    if reviewed is not True:raise ValueError('Explicit review of exact variant, condition and actual sold price required')
    if not isinstance(text,str) or len(text)>300000:raise ValueError('CSV too large')
    end=iso(as_of);cars=validate_lot(lot);cat=LocalCatalog(cars)
    rd=csv.DictReader(io.StringIO(text.lstrip('\ufeff')),delimiter=';',strict=True);rows=[];seen=set()
    try:
        if tuple(rd.fieldnames or ())!=HEADER:raise ValueError('Invalid CSV header')
        raw_rows=list(rd)
    except csv.Error as e:raise ValueError('Malformed sold CSV') from e
    for r in raw_rows:
        if len(rows)>=1000 or None in r or any(not isinstance(v,str) or len(v)>2000 for v in r.values()):raise ValueError('Invalid CSV row')
        r={k:v.strip() for k,v in r.items()};c=cat.get(r['sku']);url,key=canonical_item(r['url'])
        if key in seen:raise ValueError('Repeated listing, even across variants')
        seen.add(key)
        if r['evidence'] not in ('manual_product_research','authorized_export') or not r['review_note'] or iso(r['sold_date'])>end:raise ValueError('Missing actual sold evidence or future date')
        if not r['item_eur'] or not r['shipping_eur'] or money(r['item_eur'])<=0:raise ValueError('Unknown or invalid sold price/shipping')
        m=screen(c,r['title'])
        if m['status']=='reject':raise ValueError('Conflicting listing identity: '+key)
        # A human note attests the exact variant/state; title screening is not authentication.
        rows.append(dict(**r,listing_id=key,canonical_url=url,identity=identity(c),screen_status=m['status']))
    if not rows:raise ValueError('No individual sold evidence')
    return dict(schema='jarvis-lot-individual-sold-v59',lot_sha256=digest(encoded(lot)),as_of=as_of,source_csv=text,rows=rows,source_verified=False,pricing_approved=False)

def verify(lot,packet):
    if not isinstance(packet,dict) or packet!=prepare(lot,packet.get('source_csv'),packet.get('as_of'),reviewed=True):raise ValueError('Evidence packet changed')
    return packet['rows']
