"""Deterministic synthetic auction and lot; no provider credentials or transport."""
import json
from . import scheduled_capture_v147 as schedule
from .capture_select_v150 import select
from .capture_review_v155 import reviewed_selection
from .valuation_snapshot_v160 import freeze
from .workflow import digest
from .monitor_config_v140 import SCHEMA

NOW='2026-12-11T09:00:01+01:00'
DAY='2026-12-11'
ID='123456789012'

def configuration():
    return dict(schema=SCHEMA,query='Hot Wheels Sammlung',interval_seconds=30,max_reads=2,
                profile=dict(policy=dict(phrases=['Hot Wheels Sammlung'],max_total_cents=5000,min_quantity=10,within_seconds=3600,max_snapshot_age_seconds=300),windows_seconds=[900,120]))

def lot():
    h='a'*64
    r=dict(id=h[:16]+'-L0001',photo=h,box=[.1,.1,.4,.2],reviewed_name='Toyota Supra',name_decision='manual',name_note='fixture',status='distinct',duplicate_of='',casting='Toyota Supra',series='HW Speed Graphics',year='2015',code='CFH90',variant='standard',color='red',package='sealed',condition='new',evidence='Synthetic test only')
    return dict(schema='jarvis-photo-lot-v18',declared_quantity=25,source_evidence=[dict(photo=h,scan_sha256=h,review_sha256=h,manual_sha256=h,native_ocr=False)],rows=[r,dict(r,id=h[:16]+'-L0002',box=[.5,.1,.8,.2])])

def capture(query):
    if query!=configuration()['query']:raise ValueError('Fixture query mismatch')
    row=dict(itemId='v1|'+ID+'|0',title='Hot Wheels Sammlung TEST',buyingOptions=['AUCTION'],currentBidPrice={'value':'40.00','currency':'EUR'},shippingOptions=[{'shippingCost':{'value':'5.00','currency':'EUR'}}],itemEndDate='2026-12-11T08:10:00.000Z')
    raw=json.dumps({'itemSummaries':[row]}).encode()
    return dict(state='received',raw=raw,captured_at=NOW,raw_sha256=digest(raw))

def create_snapshot(directory):
    cfg=configuration();schedule.start(cfg,directory,NOW,authorized=True)
    result=schedule.tick(cfg,directory,NOW,clock=lambda:NOW,capture=capture,mode='fixture',authorized=True)
    if result['state']!='received' or not result['audit_ok']:raise ValueError('Synthetic capture failed')
    selection,_=select(cfg,directory,ID,NOW)
    approval=reviewed_selection(cfg,directory,selection,25,NOW,confirmed=True)
    s=freeze(cfg,directory,approval,lot(),NOW,lot_confirmed=True)
    if s['mode']!='fixture' or s['live_actions'] is not False:raise ValueError('Fixture boundary')
    return s
