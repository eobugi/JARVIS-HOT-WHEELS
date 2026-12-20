"""Portable, replayable pre-purchase scenario. No purchase, market refresh or DB write."""
from copy import deepcopy
from dataclasses import fields
from datetime import date
from decimal import Decimal
from hashlib import sha256
from . import research_session as rs, unowned_lot as u
from .profit import Costs, dec, count

SCHEMA='jarvis-purchase-snapshot-v1'
LIMIT=3_000_000

def _plain(x):
    if isinstance(x,Decimal):return format(x,'f')
    if isinstance(x,dict):return {k:_plain(v) for k,v in x.items()}
    if isinstance(x,list):return [_plain(v) for v in x]
    return x

def _day(s):
    if not isinstance(s,str) or date.fromisoformat(s).isoformat()!=s:raise ValueError('Wymagana data RRRR-MM-DD')
    return s

def create(session,as_of,costs,days,sell,discount,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź własne założenia scenariusza')
    _day(as_of);count(days)
    if not isinstance(costs,Costs):raise ValueError('Wymagany model kosztów')
    sell,discount=dec(sell),dec(discount)
    if sell>100 or discount>100:raise ValueError('Procent od 0 do 100')
    session=deepcopy(session)
    source=rs.export(session)
    assumptions=dict(costs={f.name:_plain(getattr(costs,f.name)) for f in fields(Costs)},days=days,sell_percent=_plain(sell),discount_percent=_plain(discount))
    result=_plain(rs.forecast(session,as_of,True,costs,days,sell,discount))
    # No usable sale scenario means no actionable ceiling, even at zero target.
    if not result['assumed_sold']:
        result['forecast']['max_purchase_eur']=None
        result['forecast']['target_possible_even_free']=None
    result['decision_status']='no_priced_sales' if not result['assumed_sold'] else 'partial_scenario' if not result['coverage']['complete'] else 'covered_scenario'
    packet=dict(schema=SCHEMA,as_of=as_of,session=session,session_sha256=sha256(source).hexdigest(),assumptions=assumptions,result=result,verified=False)
    if len(u.encode(packet))>LIMIT:raise ValueError('Pakiet przekracza 3 MB')
    return packet

def validate(packet):
    if not isinstance(packet,dict) or set(packet)!={'schema','as_of','session','session_sha256','assumptions','result','verified'} or packet['schema']!=SCHEMA or packet['verified'] is not False:raise ValueError('Nieprawidłowy pakiet scenariusza')
    a=packet['assumptions']
    if not isinstance(a,dict) or set(a)!={'costs','days','sell_percent','discount_percent'} or not isinstance(a['costs'],dict) or set(a['costs'])!={f.name for f in fields(Costs)}:raise ValueError('Nieprawidłowe założenia')
    expected=create(packet['session'],packet['as_of'],Costs(**a['costs']),a['days'],a['sell_percent'],a['discount_percent'],True)
    if u.encode(expected)!=u.encode(packet):raise ValueError('Pakiet zmieniony lub wynik niespójny z danymi')
    return expected

def export(packet):return u.encode(validate(packet))
def load(blob):return validate(u.load(blob,LIMIT))

def refresh(packet,as_of):
    """Recalculate against a new date using only old evidence, never refresh the market."""
    p=validate(packet);a=p['assumptions'];_day(as_of)
    if as_of<p['as_of']:raise ValueError('Nowa data nie może poprzedzać zapisanej')
    return create(p['session'],as_of,Costs(**a['costs']),a['days'],a['sell_percent'],a['discount_percent'],True)
