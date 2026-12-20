"""Tie an offline listing observation to a replayable research scenario.
No network, purchase, database write or verification of actual availability.
"""
import csv
import io
from . import browser_capture as bc, collection_finder as cf, purchase_snapshot as ps, unowned_lot as u
from .profit import Costs, money, count, signed_round
from .search import iso
from .market_match import contains

SCHEMA='jarvis-offer-analysis-v1'
LIMIT=3_100_000
MAX_AGE=7


def selected_observation(tsv, as_of, item_id):
    rows=bc.parse(tsv,as_of)
    row=next((r for r in rows if r['id']==item_id),None)
    if row is None or row['kind']!='fixed':
        raise ValueError('Wybierz obserwację Kup teraz')
    if (iso(as_of)-iso(row['date'])).days>MAX_AGE:
        raise ValueError('Obserwacja starsza niż 7 dni; skopiuj aktualną ofertę')
    if any(contains(row['title'],t) for t in ('auswahl','wahl','pro stück','je stück','einzelpreis','stückpreis','pro auto','je auto','pick your')):
        raise ValueError('Możliwa cena jednostkowa lub wybór wariantu')
    # Store only the chosen normalized observation; not the original page.
    f=io.StringIO(newline='');w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(bc.HEADER)
    w.writerow([row['url'],row['title'],row['kind'],row['price'],row['shipping'] or '',row['date']])
    return row,f.getvalue()


def create(tsv,item_id,session,as_of,quantity,shipping,cost_inputs,days,sell,discount,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź zgodność sesji z ofertą, liczbę, cenę całej kolekcji i dostawę')
    row,source=selected_observation(tsv,as_of,item_id)
    hint=cf.quantity_hint(row['title'])
    if quantity is None:quantity=hint
    count(quantity)
    if not 2<=quantity<=10000:raise ValueError('Potwierdzona liczba sztuk 2 do 10000')
    if shipping is None:shipping=row['shipping']
    if shipping is None:raise ValueError('Nieznana dostawa; wpisz potwierdzony koszt')
    inbound=str(money(shipping))
    expected={'other','fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}
    if not isinstance(cost_inputs,dict) or set(cost_inputs)!=expected:raise ValueError('Niepełne założenia kosztowe')
    costs=Costs(purchase=row['price'],inbound=inbound,**cost_inputs)
    snap=ps.create(session,as_of,costs,days,sell,discount,True)
    cov=snap['result']['coverage']
    if cov['total']>quantity:raise ValueError('W sesji więcej odrębnych sztuk niż potwierdzono w ofercie')
    priced=cov['priced'];missing=quantity-priced
    result=dict(declared_quantity=quantity,title_quantity_hint=hint,observed_shipping=row['shipping'],confirmed_shipping=inbound,confirmed_distinct=cov['total'],priced=priced,without_price=missing,unresolved_regions=cov['unresolved'],full_coverage=missing==0 and cov['unresolved']==0,unit_purchase_cost=str(signed_round((costs.purchase+costs.inbound)/quantity)))
    # Partial forecast stays visible, but do not label it a full collection ceiling.
    result['full_collection_ceiling_eur']=snap['result']['forecast']['max_purchase_eur'] if result['full_coverage'] else None
    packet=dict(schema=SCHEMA,observation_tsv=source,item_id=item_id,quantity=quantity,shipping=inbound,snapshot=snap,coverage=result,verified=False)
    if len(u.encode(packet))>LIMIT:raise ValueError('Pakiet przekracza limit')
    return packet


def validate(packet):
    if not isinstance(packet,dict) or set(packet)!={'schema','observation_tsv','item_id','quantity','shipping','snapshot','coverage','verified'} or packet['schema']!=SCHEMA or packet['verified'] is not False:raise ValueError('Nieprawidłowy pakiet oferty')
    snap=ps.validate(packet['snapshot']);a=snap['assumptions'];cost={k:v for k,v in a['costs'].items() if k not in ('purchase','inbound')}
    expected=create(packet['observation_tsv'],packet['item_id'],snap['session'],snap['as_of'],packet['quantity'],packet['shipping'],cost,a['days'],a['sell_percent'],a['discount_percent'],True)
    if u.encode(expected)!=u.encode(packet):raise ValueError('Niespójna oferta lub obliczenia')
    return expected


def export(packet):return u.encode(validate(packet))
def load(blob):return validate(u.load(blob,LIMIT))
