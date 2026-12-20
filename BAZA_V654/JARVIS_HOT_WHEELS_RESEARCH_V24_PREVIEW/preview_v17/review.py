"""Offline visual evidence and explicit name-only review. No database or publication."""
import csv, io, json, base64, html
from hashlib import sha256
from pathlib import Path
from PIL import Image,ImageDraw
from app.group_photo import open_photo
from preview_v17.vocabulary import valid_name
from preview_v16.layout_labels import box_valid

def validate(report,blob):
    if report.get('schema')!='jarvis-label-scan-v1' or report.get('source_sha256')!=sha256(blob).hexdigest() or any(report.get(k) is not False for k in ('physical_count_confirmed','variant_confirmed','pricing_approved')):raise ValueError('Niezgodne źródło lub status')
    im=open_photo(blob)
    if im.size!=(report['width'],report['height']):raise ValueError('Niezgodny rozmiar')
    ids=set()
    for r in report['labels']:
        if not isinstance(r['id'],str) or r['id'] in ids or not box_valid(r['box']) or r.get('confirmed') is not False:raise ValueError('Nieprawidłowa etykieta')
        ids.add(r['id'])
    return im

def template(report):
    f=io.StringIO();w=csv.writer(f,delimiter=';');w.writerow(('id','decision','name','note'))
    for r in report['labels']:w.writerow((r['id'],'pending','',''))
    return f.getvalue()

def decisions(report,text):
    if len(text)>500000:raise ValueError('Za duży plik decyzji')
    r=csv.DictReader(io.StringIO(text.lstrip('\ufeff')),delimiter=';')
    if r.fieldnames!=['id','decision','name','note']:raise ValueError('Niezgodny nagłówek')
    expected={x['id']:x for x in report['labels']};seen=set();out=[]
    for x in r:
        if None in x or any(v is None for v in x.values()) or x['id'] not in expected or x['id'] in seen:raise ValueError('Nieznany lub powtórzony ID')
        seen.add(x['id']);d=x['decision'];name=x['name'].strip();note=x['note'].strip()
        if d not in ('pending','accept','correct','reject') or len(note)>500 or any(ord(c)<32 for c in note):raise ValueError('Nieprawidłowa decyzja')
        if d=='accept':
            if not expected[x['id']]['name'] or name!=expected[x['id']]['name'] or not note:raise ValueError('Zatwierdzenie wymaga dokładnej sugestii i notatki')
            valid_name(name)
        elif d=='correct':
            valid_name(name)
            if not note:raise ValueError('Korekta wymaga notatki')
        elif name:raise ValueError('Odrzucony lub oczekujący wiersz nie może mieć nazwy')
        out.append(dict(id=x['id'],decision=d,name=name,note=note,name_reviewed=d in ('accept','correct'),variant_confirmed=False,physical_count_confirmed=False,pricing_approved=False))
    if seen!=set(expected):raise ValueError('Brak decyzji dla części etykiet')
    return out

def visual(report,blob):
    im=validate(report,blob);im.thumbnail((1500,1500));d=ImageDraw.Draw(im)
    for r in report['labels']:
        l,t,a,b=r['box'];coords=(round(l*im.width),round(t*im.height),round(a*im.width),round(b*im.height))
        color='#ffff00' if r['name'] else '#ff8844';d.rectangle(coords,outline=color,width=3);d.text((coords[0],max(0,coords[1]-13)),r['id'].split('-')[-1],fill=color,stroke_width=1,stroke_fill='black')
    f=io.BytesIO();im.save(f,'JPEG',quality=90);return f.getvalue()

def page(report,blob):
    e=lambda v:html.escape(str(v),quote=True)
    im=validate(report,blob)
    img=base64.b64encode(visual(report,blob)).decode()
    rows=[]
    for r in report['labels']:
        l,t,a,b=r['box'];w,h=im.size;pad=.025
        crop=im.crop((max(0,int((l-pad)*w)),max(0,int((t-pad)*h)),min(w,int((a+pad)*w)+1),min(h,int((b+pad)*h)+1)));crop.thumbnail((400,200));f=io.BytesIO();crop.save(f,'JPEG',quality=90)
        rows.append('<tr><td>'+e(r['id'].split('-')[-1])+'</td><td><img width="230" src="data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()+'"></td><td>'+e(r['name'] or 'Konflikt')+'</td><td>'+e(r['text'])+'</td><td>'+e(', '.join(r['alternatives']))+'</td></tr>')
    raw=''.join('<li>'+e(x['tile'])+' | '+e(x['text'])+' | '+e(x['confidence'])+'</li>' for x in report['observations'])
    return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><title>JARVIS | Przegląd etykiet</title><style>body{font:16px system-ui;margin:1.5rem;max-width:1200px}img{max-width:100%;height:auto}td,th{padding:.5rem;text-align:left;border-bottom:1px solid #ccc}table{border-collapse:collapse} .wrap{overflow:auto}</style><h1>JARVIS | Przegląd etykiet</h1><p>Źródło: '+e(report['source_sha256'])+'</p><p>Tryb: '+('Apple Vision' if report['native_ocr'] else 'TEST z podstawionym OCR')+'. Etykiety nie są liczbą samochodzików. Wszystkie sugestie wymagają kontroli. Nieznane pozycje mogą nie mieć oznaczenia.</p><img src="data:image/jpeg;base64,'+img+'"><div class="wrap"><table><thead><tr><th>ID</th><th>Wycinek napisu</th><th>Sugestia</th><th>OCR</th><th>Alternatywy</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></div><details><summary>Wszystkie surowe odczyty OCR (także bez dopasowania)</summary><ul>'+raw+'</ul></details><p>Plik review.csv: accept lub correct, pełna nazwa i notatka; reject bez nazwy. Wariant i cena pozostają niepotwierdzone.</p></html>'

def manual_rows(report,text):
    """A human can add a missing name from an explicitly marked region. No car count."""
    if len(text)>500000:raise ValueError('Za duży plik ręcznych obserwacji')
    r=csv.DictReader(io.StringIO(text.lstrip('\ufeff')),delimiter=';')
    if r.fieldnames!=['left','top','right','bottom','name','note']:raise ValueError('Niezgodny nagłówek ręcznych obserwacji')
    out=[];seen=set()
    for i,x in enumerate(r,1):
        if i>200 or None in x or any(v is None for v in x.values()):raise ValueError('Nieprawidłowa obserwacja')
        try:box=[int(x[k]) for k in ('left','top','right','bottom')]
        except ValueError:raise ValueError('Współrzędne 0 do 1000') from None
        b=[v/1000 for v in box];key=tuple(box)
        if not box_valid(b) or key in seen:raise ValueError('Nieprawidłowy lub powtórzony obszar')
        seen.add(key);name=valid_name(x['name']);note=x['note'].strip()
        if not note or len(note)>500 or any(ord(c)<32 for c in note):raise ValueError('Wymagana notatka')
        out.append(dict(id=report['source_sha256'][:16]+f'-M{i:04d}',decision='manual',name=name,note=note,box=b,name_reviewed=True,variant_confirmed=False,physical_count_confirmed=False,pricing_approved=False))
    return out
