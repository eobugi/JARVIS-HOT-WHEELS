"""Offline inspection with V419 desk geometry. No script or external assets."""
import html,base64,json
from io import BytesIO
from hashlib import sha256
from PIL import Image,ImageOps
from .scale_v441 import detect
from .card_regions_v437 import lower_card
from .straighten_v445 import straighten
from .clean_v446 import filter_words
from .library_v449 import prepare,compare

def build(raw,desk,records):
    digest=sha256(raw).hexdigest()
    if digest!=desk['photo_sha256']:raise ValueError('Different photo')
    catalog=prepare(records,digest)
    with Image.open(BytesIO(raw)) as src:
        if src.width*src.height>24000000:raise ValueError('Photo size')
        im=ImageOps.exif_transpose(src).convert('RGB')
    result=detect(im)
    result.update(rows=[],photo_sha256=digest,network=False)
    page=['''<!doctype html><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
    <style>body{background:#102332;color:white;font:18px system-ui;margin:4%}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}article{padding:18px;background:#1f3a4b;border-radius:14px}img{width:100%}b{color:#91e7cd}</style>
    <h1>Hot Wheels · V449</h1><p>Propozycje do sprawdzenia. Wycena wyłączona.</p><main>''']
    for number,b in enumerate(result['boxes'],1):
        x,y,r,t=b
        words=[]
        for row in desk['rows']:
            for obs in row['observations']:
                l,u,a,v=obs['box']
                if x<=(l+a)*im.width/2<r and y<=(u+v)*im.height/2<t:
                    words.append(obs)
        text,rejected=filter_words(words)
        crop,angle=straighten(im.crop(b))
        item=compare(lower_card(crop,(0,0,*crop.size)),catalog,text)
        item.update(angle=angle,rejected=rejected)
        result['rows'].append(dict(item,box=b,text=text))
        buf=BytesIO()

        crop.thumbnail((360,360))
        crop.save(buf,'PNG')
        data=base64.b64encode(buf.getvalue()).decode()
        status='Propozycja' if item['state']=='proposal' else 'Niepewne'
        page.append(f'<article><img alt="Kadr {number}" src="data:image/png;base64,{data}"><p><b>{number} · {status}</b></p>OCR · {html.escape(text or "brak")}')
        page.append(f'<p>Korekta {angle}° · odrzucone odczyty {sum(rejected.values())}</p>')
        if not catalog:page.append('<p>Brak zdjęć referencyjnych</p>')
        for c in item['candidates']:
            page.append('<p>'+html.escape(c['variant'])+f' ({c["views"]} ujęć)'+' · '+str(round(c['score'],3))+'</p>')
        page.append('</article>')
    return result,''.join(page)+'</main>'
