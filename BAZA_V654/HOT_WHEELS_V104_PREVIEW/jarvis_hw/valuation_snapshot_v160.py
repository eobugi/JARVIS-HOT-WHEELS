"""Freeze a manually reviewed, current lot for later historical analysis only."""
import base64,json
from .capture_review_v155 import verify_review
from .capture_select_v150 import select
from .capture_diff_v146 import compare
from .listing_review_v135 import review
from .auction_lot_link_v153 import bind
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest

SCHEMA='jarvis-historical-lot-v160'
def _copy(obj):return json.loads(encoded(obj))
def _build(cfg,record,approval,lot,at):
    if approval.get('schema')!='jarvis-capture-review-v155':raise ValueError('Valuation-only review required')
    selection=approval['selection'];ev=approval['evidence'];view=compare(cfg,record,at)
    if not 0 <= (timestamp(at)-timestamp(record['captured_at'])).total_seconds() <= 120:raise ValueError('Historical freeze outside review window')
    rows=[r for r in view['rows'] if r['id']==selection['listing_id'] and r['review_candidate']]
    if len(rows)!=1:raise ValueError('Candidate not found')
    x=rows[0]; expected=dict(schema='jarvis-capture-selection-v150',number=record['number'],config_sha256=record['config_sha256'],capture_sha256=digest(encoded(record)),raw_sha256=record['raw_sha256'],mode=record['mode'],listing_id=x['id'],title=x['title'],url=x['url'],total_cents=x['total_cents'],source_authenticated=False)
    if expected!=selection:raise ValueError('Selection mismatch')
    raw=base64.b64decode(record['raw_b64'],validate=True)
    rebuilt=review(raw,record['captured_at'],x['id'],ev['review']['quantity'],ev['as_of'],confirmed=True)
    if approval!=dict(schema='jarvis-capture-review-v155',selection=expected,evidence=rebuilt):raise ValueError('Review mismatch')
    link=bind(rebuilt,lot,at,confirmed=True)
    return _copy(dict(schema=SCHEMA,config=cfg,capture=record,approval=approval,lot=lot,link=link,frozen_at=at,mode=record['mode'],historical_only=True,source_authenticated=False,live_actions=False))

def freeze(cfg,directory,approval,lot,now,*,lot_confirmed=False):
    if lot_confirmed is not True:raise ValueError('Explicit lot confirmation required')
    verify_review(cfg,directory,approval,now)
    current,record=select(cfg,directory,approval['selection']['listing_id'],now)
    if current!=approval['selection']:raise ValueError('Capture changed')
    return _build(cfg,record,approval,lot,now)

def verify(snapshot):
    if not isinstance(snapshot,dict) or snapshot.get('schema')!=SCHEMA:raise ValueError('Snapshot schema')
    rebuilt=_build(snapshot['config'],snapshot['capture'],snapshot['approval'],snapshot['lot'],snapshot['frozen_at'])
    if encoded(rebuilt)!=encoded(snapshot):raise ValueError('Snapshot changed')
    return rebuilt
