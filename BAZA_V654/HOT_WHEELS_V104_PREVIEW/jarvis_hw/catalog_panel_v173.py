"""Offline filtered Polish report, preserving global warnings and historical scope."""
from html import escape
from .catalog_search_v170 import search


def render(root,**filters):
    d=search(root,**filters);e=lambda v:escape(str(v),quote=True)
    def money(c):return f'{c//100},{c%100:02d} €'
    head='''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>JARVIS | Przegląd kolekcji</title><style>body{font:16px system-ui;max-width:980px;margin:auto;padding:16px;background:#f4f6fa;color:#192637}article{background:white;border:1px solid #dce2ea;border-radius:12px;padding:14px;margin:12px 0;overflow-wrap:anywhere}small{color:#485467}h2{font-size:19px}strong{font-variant-numeric:tabular-nums}</style><h1>Przegląd kolekcji</h1><p>Wyłącznie historyczne ceny. Brak bieżących ofert, zakupów i powiadomień.</p>'''
    warnings=''
    if not d['ok']:warnings='<h2>Uwaga: niepełny katalog</h2><ul>'+''.join('<li>'+e(x['file'])+' : '+e(x['reason'])+'</li>' for x in d['errors'])+'</ul>'
    rows=[]
    for r in d['rows']:
        label='DANE TESTOWE' if r['mode']=='fixture' else 'Źródło deklarowane, nie uwierzytelnione'
        analyses=''.join(f'<li>{e(a["analysis_as_of"])}: wycenione {a["priced"]}/{r["quantity"]}; <small>{e(a["bundle"])}</small></li>' for a in r['analyses']) or '<li>Brak analiz</li>'
        rows.append(f'<article><small>{e(label)} | {e(r["listing_id"])}</small><h2>{e(r["title"])}</h2><p>{e(r["frozen_at"])} | {r["quantity"]} szt. | historyczny koszt <strong>{money(r["total_cents"])}</strong></p><p>Największe pokrycie jednej analizy: {r["best_priced"]}/{r["quantity"]}</p><small>{e(r["snapshot"])}</small><ul>{analyses}</ul></article>')
    return head+f'<p>Pasujące zapisy: {d["matched"]} z {d["verified_snapshots"]}; wszystkie zweryfikowane analizy: {d["verified_bundles"]}</p>'+warnings+(''.join(rows) or '<p>Brak pasujących zapisów.</p>')+'</html>'
