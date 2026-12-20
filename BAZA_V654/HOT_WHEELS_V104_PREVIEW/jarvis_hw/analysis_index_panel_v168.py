"""Static Polish collection history built only from verified local records."""
from html import escape
from .analysis_history_v166 import index

def render(root):
    data=index(root);e=lambda v:escape(str(v),quote=True)
    def money(c):return f'{c//100},{c%100:02d} €'
    sections=[]
    for g in data['groups']:
        content=[]
        for s in g['snapshots']:
            analyses=''.join(f'<li>{e(a["analysis_as_of"])}: wycenione {a["priced"]}, niewycenione {a["unpriced"]}<br><small>{e(a["bundle"])}</small></li>' for a in s['analyses']) or '<li>Brak analiz</li>'
            content.append(f'<article><h3>{e(s["title"])}</h3><p>Zapis: {e(s["frozen_at"])} • {s["quantity"]} szt. • historyczna cena {money(s["bid_cents"])} + dostawa {money(s["shipping_cents"])}</p><small>{e(s["snapshot"])}</small><ul>{analyses}</ul></article>')
        label='DANE TESTOWE' if g['mode']=='fixture' else 'Źródło deklarowane, nie uwierzytelnione'
        sections.append(f'<section><h2>{e(label)} | {e(g["listing_id"])}</h2><p>Różne wersje kolekcji: {g["distinct_lots"]}</p>'+''.join(content)+'</section>')
    errors=''.join('<li>'+e(x['file'])+' : '+e(x['reason'])+'</li>' for x in data['errors'])
    return '''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>JARVIS | Historia kolekcji</title><style>body{font:16px system-ui;max-width:1000px;margin:auto;padding:20px;background:#f4f6fa;color:#192637}article,section{background:white;border:1px solid #dce2ea;border-radius:12px;padding:14px;margin:12px 0;overflow-wrap:anywhere}h2{font-size:19px}small{color:#485467}li{margin:8px 0}</style><h1>Historia kolekcji</h1><p>Wyłącznie zapisane ceny historyczne. Brak bieżącej ceny, brak wysyłki i licytacji.</p>'''+f'<p>Zweryfikowane zapisy: {data["verified_snapshots"]}; analizy: {data["verified_bundles"]}</p>'+('<h2>Uwaga: niepełny katalog</h2><ul>'+errors+'</ul>' if errors else '')+(''.join(sections) or '<p>Brak zapisów.</p>')+'</html>'
