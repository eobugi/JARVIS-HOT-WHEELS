"""Private offline comparison desk and reusable provisional bank."""
import html,base64,json
from pathlib import Path
from .photos_v450 import sha
from .replay_v453 import evaluate

def export_bank(records):
    return json.dumps([dict(r,image=base64.b64encode(r['image']).decode(),reviewed=False) for r in records],ensure_ascii=False)

def load_bank(data):
    records=json.loads(data)
    for r in records:
        raw=base64.b64decode(r['image'],validate=True)
        if sha(raw)!=r['sha256'] or not r.get('parent_sha256'):raise ValueError('Bad reference')
        r.update(image=raw,reviewed=False)
    return records

def render(report,refs,queries):
    esc=html.escape
    images={r['sha256']:r for r in refs}
    def figure(record,title):
        data=base64.b64encode(record['image']).decode()
        return f'<figure><img alt="{esc(title)}" src="data:image/png;base64,{data}"><figcaption>{esc(title)}</figcaption></figure>'
    body=['''<!doctype html><html lang="pl"><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>Hot Wheels · Porównanie</title><style>body{background:#0d1924;color:#edf6ff;font:16px/1.45 system-ui;margin:4% auto;padding:0 4%;max-width:1080px}article{background:#192c3b;padding:16px;margin:18px 0;border-radius:16px}section{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}figure{margin:0}img{width:100%;border-radius:8px}figure:first-child img{outline:2px solid #6de8ce}b{color:#8bedda}small{color:#fcbd87}@media(max-width:700px){section{grid-template-columns:1fr 1fr}figcaption{font-size:13px}}</style>
<b>JARVIS · V454</b><h1>Porównanie zdjęć aut</h1><p>Pierwszy kadr w ramce to badane zdjęcie. Dalej widać trzy najbliższe dopasowania. Nazwy pochodzą z wcześniejszych opisów kolekcji. Warianty niepotwierdzone.</p>''']
    for i,(query,row) in enumerate(zip(queries,report['rows']),1):
        choices=row['candidates'][:3]
        pos=next((j for j,c in enumerate(choices,1) if c['variant']==row['expected']),None)
        note='Brak w bazie' if not row['present'] else f'Pozycja zgodna z opisem {pos}' if pos else 'Poza pierwszą trójką'
        body.append(f'<article><small>{i} · {note}</small><section>'+figure(query,row['expected']))
        for j,c in enumerate(choices,1):
            body.append(figure(images[c['sha256']],str(j)+'. '+c['variant']))
        body.append('</section></article>')
    return ''.join(body)+'</html>'
