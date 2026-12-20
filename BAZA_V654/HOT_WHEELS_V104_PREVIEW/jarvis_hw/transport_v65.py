"""Compare explicitly quoted delivery and pickup; no route or market assumptions."""
from decimal import Decimal
from .sold_evidence_v59 import money
from app.profit import dec,signed_round

def compare(options):
    if not isinstance(options,list) or not 1<=len(options)<=20:raise ValueError('Invalid transport options')
    out=[]; seen=set()
    for x in options:
        if not isinstance(x,dict) or set(x)!={'name','mode','delivery_eur','roundtrip_km','eur_per_km','extras_eur','hours','eur_per_hour','note'}:raise ValueError('Invalid option')
        name=x['name']; mode=x['mode']
        if not isinstance(name,str) or not name.strip() or len(name)>100 or name in seen or mode not in ('delivery','pickup') or not isinstance(x['note'],str) or not x['note'].strip():raise ValueError('Invalid transport description')
        seen.add(name); d=money(x['delivery_eur']); km=dec(x['roundtrip_km']); rate=dec(x['eur_per_km']); extra=money(x['extras_eur']); hours=dec(x['hours']); hourly=money(x['eur_per_hour'])
        if (mode=='delivery' and (km or rate)) or (mode=='pickup' and d):raise ValueError('Mixed transport mode')
        cash=signed_round(d+km*rate+extra); time=signed_round(hours*hourly)
        out.append(dict(assumptions=x,cash_eur=str(cash),time_eur=str(time),economic_eur=str(cash+time)))
    return dict(schema='jarvis-transport-v65',options=out,cash_order=[r['assumptions']['name'] for r in sorted(out,key=lambda r:Decimal(r['cash_eur']))],economic_order=[r['assumptions']['name'] for r in sorted(out,key=lambda r:Decimal(r['economic_eur']))],quotes_verified=False,route_verified=False)
