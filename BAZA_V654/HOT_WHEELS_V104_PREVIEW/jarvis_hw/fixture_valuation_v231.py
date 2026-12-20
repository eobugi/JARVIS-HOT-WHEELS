"""Exercise existing historical valuation with explicitly fictitious sales."""
import csv,io
from .fixture_auction_v230 import DAY,NOW
from .sales_intake_v62 import FIELDS
from .sales_provenance_v156 import prepare,approval_code
from .valuation_bundle_v162 import build,compare,verify


def decisions(lot):
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=FIELDS,delimiter=';');w.writeheader()
    for i in range(1,4):
        w.writerow(dict(sku=lot['rows'][0]['id'],url='https://www.ebay.de/itm/'+str(123456780000+i),title='Hot Wheels Toyota Supra CFH90 red',sold_date='2026-12-01',item_eur='10.00',shipping_eur='2.00',evidence='authorized_export',review_note='Synthetic fixture, not a real sale',kind='sold'))
    e=prepare(lot,f.getvalue().encode(),DAY,'authorized_ebay_de_export',NOW,reviewed=True)
    ids=['S0001','S0002','S0003']
    return [dict(envelope=e,accepted=ids,confirmation='ACCEPT '+approval_code(lot,e,ids))]

def bundles(snapshot):
    if snapshot.get('mode')!='fixture' or snapshot.get('live_actions') is not False:raise ValueError('Fixture only')
    cost=dict(other='0',fee_percent='10',fee_fixed_per_order='0',packing_per_order='1',outbound_per_order='0',target_profit='2')
    scenario=dict(name='base',basis='median',sell_percent='100',discount_percent='0',days=30)
    inputs=decisions(snapshot['lot'])
    a=build(snapshot,[],DAY,cost,[scenario]);b=build(snapshot,inputs,DAY,cost,[scenario]);c=build(snapshot,inputs,DAY,dict(cost,packing_per_order='2'),[scenario])
    return a,b,c

def check(a,b,c):
    x,y,z=map(verify,(a,b,c))
    if not all(r['mode']=='fixture' and r['live_price_known'] is False and r['source_authenticated'] is False and r['purchase_approved'] is False and r['bid'] is False and r['push'] is False for r in (x,y,z)):raise ValueError('Unsafe result')
    if x['coverage']['priced']!=0 or x['scenarios'][0]['forecast'] is not None or x['scenarios'][0]['hypothetical_historical_ceiling_eur'] is not None:raise ValueError('Invented prices')
    if y['coverage']['priced']!=2 or y['coverage']['unpriced']!=23 or y['historical_bid_cents']!=4000 or y['historical_shipping_cents']!=500:raise ValueError('Unexpected calculation')
    delta=compare(b,c)['rows'][0]['hypothetical_ceiling_delta_eur']
    if delta!='-2.00':raise ValueError('Cost sensitivity mismatch')
    return dict(priced=2,unpriced=23,historical_total_cents=4500,packing_delta_eur=delta)
