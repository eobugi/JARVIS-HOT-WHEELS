"""EBAY68: affordability of acquisition including travel, based on explicit scenarios."""
from .profit import Costs,evaluate,money,count,signed_round
from decimal import Decimal

def plan(quantity,expected_sold,unit_gross,purchase,delivery,travel,other,fee_percent,fee_fixed,packing,outbound,target,days):
    count(quantity);count(expected_sold,True);count(days)
    if quantity>10000 or expected_sold>quantity:raise ValueError('Sprzedaż nie może przekraczać liczby sztuk (maks. 10000)')
    purchase,delivery,travel,other=map(money,(purchase,delivery,travel,other));gross=money(unit_gross)
    rows=[]
    for label,inbound in [('delivery',delivery),('pickup',travel)]:
        c=Costs(purchase,inbound,other,fee_percent,fee_fixed,packing,outbound,target)
        r=evaluate(c,[gross]*expected_sold,days)
        rows.append(dict(mode=label,inbound_eur=str(inbound),cash_at_purchase_eur=str(purchase+inbound+other),cost_per_acquired_eur=str(signed_round((purchase+inbound+other)/quantity)),expected_sold=expected_sold,unsold=quantity-expected_sold,profit_eur=str(r['profit_before_tax_eur']),max_purchase_eur=str(r['max_purchase_eur']) if r['max_purchase_eur'] is not None else None,kind='user_assumptions_not_market_valuation'))
    return rows
