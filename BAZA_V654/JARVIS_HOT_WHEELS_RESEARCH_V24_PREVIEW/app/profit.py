"""EBAY02: explicit EUR assumptions; conservative fee rounding per expected order."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, ROUND_CEILING
from dataclasses import dataclass
CENT=Decimal('0.01')
def dec(v):
    if isinstance(v,bool) or isinstance(v,float): raise ValueError('Użyj tekstu dziesiętnego lub liczby całkowitej')
    if isinstance(v,str) and ',' in v and '.' not in v and v.count(',')==1: v=v.replace(',','.')
    try: d=Decimal(v)
    except (InvalidOperation,TypeError,ValueError): raise ValueError('Nieprawidłowa liczba')
    if not d.is_finite() or d<0 or d>Decimal('100000000'): raise ValueError('Nieprawidłowy zakres')
    return d

def money(v):
    d=dec(v)
    if d!=d.quantize(CENT): raise ValueError('Kwota musi mieć najwyżej dwa miejsca po przecinku')
    return d.quantize(CENT)
def count(v,allow_zero=False):
    if type(v) is not int or v<(0 if allow_zero else 1) or v>1000000: raise ValueError('Nieprawidłowa liczba sztuk/zamówień/dni')
    return v

def signed_round(v): return v.quantize(CENT,rounding=ROUND_HALF_UP)

@dataclass(frozen=True)
class Costs:
    purchase: str
    inbound: str
    other: str
    fee_percent: str
    fee_fixed_per_order: str
    packing_per_order: str
    outbound_per_order: str
    target_profit: str
    def __post_init__(self):
        for key in ('purchase','inbound','other','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'): object.__setattr__(self,key,money(getattr(self,key)))
        rate=dec(self.fee_percent)/100
        if rate>=1: raise ValueError('Prowizja musi być poniżej 100%')
        object.__setattr__(self,'fee_percent',rate*100)

def evaluate(costs, gross_per_order, days, kind='forecast'):
    if kind not in ('forecast','actual'): raise ValueError('Typ kalkulacji')
    count(days); gross=[money(x) for x in gross_per_order]; n=len(gross)
    rate=costs.fee_percent/100
    variable_fee=sum(((x*rate).quantize(CENT,rounding=ROUND_CEILING) for x in gross),Decimal(0))
    fixed=costs.fee_fixed_per_order*n
    ops=(costs.packing_per_order+costs.outbound_per_order)*n+costs.inbound+costs.other
    revenue=sum(gross,Decimal(0)); net=revenue-variable_fee-fixed-ops
    # Guaranteed break-even gross under a worst-case extra cent of rounding per order.
    threshold=((costs.purchase+fixed+ops+CENT*n)/(1-rate)).quantize(CENT,rounding=ROUND_CEILING) if n else None
    max_buy=net-costs.target_profit
    return {'kind':kind,'cost_basis':'user_configured_fee_and_cost_model_not_reconciled_transactions','days':days,'orders':n,'gross_eur':signed_round(revenue),'fee_eur':signed_round(variable_fee+fixed),'other_costs_eur':signed_round(ops),'purchase_eur':costs.purchase,'profit_before_tax_eur':signed_round(net-costs.purchase),'break_even_gross_conservative_eur':threshold,'max_purchase_eur':max_buy if max_buy>=0 else None,'target_possible_even_free':max_buy>=0,'roi_percent':signed_round((net-costs.purchase)/(costs.purchase+ops+variable_fee+fixed)*100) if costs.purchase+ops+variable_fee+fixed else None}

def scenarios(costs, conservative, optimistic, days):
    if sum(map(money,conservative))>sum(map(money,optimistic)): raise ValueError('Scenariusz ostrożny przewyższa optymistyczny')
    return {'conservative':evaluate(costs,conservative,days),'optimistic':evaluate(costs,optimistic,days)}
