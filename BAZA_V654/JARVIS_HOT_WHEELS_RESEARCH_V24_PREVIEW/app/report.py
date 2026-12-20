"""Static local report. No external resources, scripts or account actions."""
from html import escape
from pathlib import Path

def write_report(result,path):
    def e(v): return escape(str(v),quote=True)
    rows=[]
    for r in result['ranked']+result['unranked']:
        f=r['forecast']; lo=f['conservative'] if f else {}; hi=f['optimistic'] if f else {}
        def fmt(d,k): return e(d[k]) if d.get(k) is not None else 'brak'
        rows.append('<tr><td>'+e(r['lot_id'])+'</td><td>'+e(r['priced_quantity'])+'/'+e(r['quantity'])+'</td><td>'+fmt(lo,'profit_before_tax_eur')+'</td><td>'+fmt(hi,'profit_before_tax_eur')+'</td><td>'+fmt(lo,'max_purchase_eur')+'</td><td>'+e('; '.join(r['missing']) or 'Wymaga decyzji użytkownika')+'</td><td><a rel="noreferrer" href="'+e(r['url'])+'">Otwórz ofertę</a></td></tr>')
    data=result['ranked']+result['unranked']; demo=any(x['synthetic'] for x in data)
    assumptions=data[0]['assumptions'] if data else {}
    html='''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>JARVIS | panel okazji</title><style>body{font:16px system-ui;margin:2rem;color:#17233a;background:#f5f7fb}main{max-width:1100px;margin:auto}table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;padding:.8rem;border-bottom:1px solid #dce2ec}th{background:#e5eaf2}a{color:#1454a0}.wrap{overflow:auto}p{line-height:1.55}</style><main><h1>JARVIS | Hot Wheels eBay DE</h1>'''
    html+='<h2>'+('DEMO: wyłącznie fikcyjne dane' if demo else 'Prognoza na danych ręcznie potwierdzonych')+'</h2><p>Kwoty w EUR, zysk przed podatkiem. Ranking według scenariusza ostrożnego. Bez automatycznego zakupu. Brak danych oznacza brak wyceny.</p><div class="wrap"><table><thead><tr><th>Kolekcja</th><th>Wycenione sztuki</th><th>Zysk ostrożny</th><th>Zysk optymistyczny</th><th>Maks. zakup (ostrożny)</th><th>Braki</th><th>Źródło</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    html+='<p>Założenia: wszystkie sztuki sprzedane w ciągu '+e(assumptions.get('days','?'))+' dni, jedno zamówienie na sztukę. To założenie, bez prognozy tempa sprzedaży. Minimum porównań: '+e(assumptions.get('min_sold','?'))+'. Okno danych: '+e(assumptions.get('max_age_days','?'))+' dni. Dolna i górna cena z obserwowanych sprzedaży, bez gwarancji.</p></main></html>'
    with Path(path).open('x',encoding='utf-8') as f: f.write(html)
