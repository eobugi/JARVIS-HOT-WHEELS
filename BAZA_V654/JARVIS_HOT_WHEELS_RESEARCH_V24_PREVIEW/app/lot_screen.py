"""Conservative collection title triage, never infer quantity from model year or series."""
import re
from .market_match import norm
from .profit import money,signed_round
from decimal import Decimal

def quantity_hint(title):
    if not isinstance(title,str) or len(title)>500:raise ValueError('Tytuł')
    n=norm(title)
    # Only explicit quantity words, not set numbers, years or 1:64 scale.
    vals={int(x) for x in re.findall(r'\b(\d{1,4})\s*(?:stuck|stueck|stk|autos|fahrzeuge|modelle|modellautos|cars|pcs)\b',n)}
    # Explicit pack/lot count, only in collection context; not scale or series.
    if re.search(r'\b(?:konvolut|sammlung|paket|pack|lot|set)\b',n):
        vals.update(int(x) for x in re.findall(r'\b(\d{1,4})\s*(?:er\s+pack|x\b)',n))
        vals.update(int(x) for x in re.findall(r'\b(\d{1,4})er\s+pack\b',n))
    ambiguous=bool(re.search(r'\b(?:ca|circa|etwa|uber|mehr als|mindestens|bis zu|wahl|auswahl|je|pro|einzelpreis|stuckpreis|stueckpreis|matchbox|siku|majorette)\b',n)) or bool(re.search(r'\d\s*[-–/]\s*\d+\s*(?:st[uü]ck|stk|autos|cars)',title,re.I))
    qty=next(iter(vals)) if len(vals)==1 and not ambiguous else None
    if qty is not None and not 2<=qty<=1000:qty=None
    return qty

def triage(rows,max_unit):
    ceiling=money(max_unit);out=[]
    for r in rows:
        qty=quantity_hint(r['title']); total=None; unit=None
        if not r['conflict'] and r['kind']=='fixed' and r['total'] is not None and qty:
            total=money(r['total']);unit=signed_round(total/qty)
        out.append(dict(id=r['item_id'],title=r['title'],url=r['url'],quantity_hint=qty,unit_eur=str(unit) if unit is not None else None,within_budget=total<=ceiling*qty if unit is not None else None,manual_quantity_review=True,profit_estimate=None))
    return sorted(out,key=lambda r:(r['within_budget'] is not True,r['unit_eur'] is None,money(r['unit_eur']) if r['unit_eur'] is not None else 0,r['id']))
