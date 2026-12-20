"""EBAY24: cash recovery forecast, entire purchase cost counted, residual value not assumed."""
from decimal import Decimal
from .profit import evaluate,money,count

def forecast(costs,quantity,sold_counts,gross,days):
    count(quantity)
    if quantity>10000:raise ValueError('Maksymalnie 10000 sztuk')
    if not isinstance(sold_counts,list) or not 1<=len(sold_counts)<=20:raise ValueError('Podaj 1 do 20 scenariuszy')
    gross=money(gross); per=[]
    for n in sorted(set(count(x,True) for x in sold_counts)):
        if n>quantity:raise ValueError('Sprzedaż przekracza liczbę sztuk')
        r=evaluate(costs,[gross]*n,days)
        per.append({'sold':n,'remaining':quantity-n,'sold_percent':(Decimal(n)*100/quantity).quantize(Decimal('.01')),'cash_result_before_tax_eur':r['profit_before_tax_eur'],'gross_eur':r['gross_eur'],'fee_eur':r['fee_eur'],'max_purchase_eur':r['max_purchase_eur']})
    one=evaluate(costs,[gross],days);zero=evaluate(costs,[],days); contribution=one['profit_before_tax_eur']-zero['profit_before_tax_eur']
    def minimum(target):
        if zero['profit_before_tax_eur']>=target:return 0
        if contribution<=0:return None
        n=int(((target-zero['profit_before_tax_eur'])/contribution).to_integral_value(rounding='ROUND_CEILING'))
        return n if n<=quantity else None
    return {'kind':'cash_recovery_forecast_not_accounting_profit','quantity':quantity,'gross_per_order_eur':gross,'days':days,'unsold_value_assumed_eur':0,'break_even_units':minimum(Decimal(0)),'target_units':minimum(costs.target_profit),'scenarios':per}
