"""Generate manual search links only from name-reviewed rows; no prices inferred."""
import csv,io
from app.research_workbench import queries
from preview_v17.vocabulary import valid_name

def queue(rows):
    out=[]
    for r in rows:
        if r['name_reviewed'] is not True:continue
        if r['variant_confirmed'] is not False or r['pricing_approved'] is not False or r['physical_count_confirmed'] is not False:raise ValueError('Nieprawidłowy status przeglądu')
        name=valid_name(r['name']);links=queries(name)
        # Prefer exact casting, not simplified name or an inferred variant.
        link=next(q for q in links if q['reason']=='Pełna nazwa')
        out.append(dict(id=r['id'],model=name,query=link['query'],active=link['active'],sold=link['sold'],status='Sprawdź wariant i rzeczywistą cenę sprzedaży',price='',variant_confirmed=False))
    return out

def csv_bytes(rows):
    f=io.StringIO();keys=('id','model','query','active','sold','status','price','variant_confirmed');w=csv.DictWriter(f,fieldnames=keys,delimiter=';');w.writeheader()
    for r in rows:
        w.writerow({k:("'"+str(r[k]) if str(r[k]).lstrip().startswith(('=','+','-','@')) else r[k]) for k in keys})
    return f.getvalue().encode('utf-8-sig')

def page(rows):
    import html
    e=lambda v:html.escape(str(v),quote=True)
    cells=''.join('<tr><td>'+e(r['id'])+'</td><td>'+e(r['model'])+'</td><td><a rel="noreferrer" href="'+e(r['active'])+'">Oferty</a> | <a rel="noreferrer" href="'+e(r['sold'])+'">Zakończone sprzedażą</a></td><td>Wariant do sprawdzenia</td></tr>' for r in rows)
    return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>JARVIS | Badanie cen</title><style>body{font:16px system-ui;margin:1.5rem}td,th{padding:.6rem;text-align:left;border-bottom:1px solid #ccc}table{border-collapse:collapse}</style><h1>JARVIS | Badanie cen</h1><p>Ręcznie zatwierdzone nazwy, nie warianty. Linki wyszukiwania nie potwierdzają ceny ani sprzedaży. Program nie pobiera ofert. Kliknięcie otwiera eBay.</p><table><thead><tr><th>ID</th><th>Model</th><th>Wyszukiwanie</th><th>Status</th></tr></thead><tbody>'+cells+'</tbody></table></html>'
