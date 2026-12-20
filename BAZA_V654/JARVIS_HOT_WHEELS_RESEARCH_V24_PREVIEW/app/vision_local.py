"""EBAY52/53: optional native Mac OCR, followed by limited reference matching.
Linux can test the protocol and candidate logic; Apple Vision execution requires macOS.
"""
from pathlib import Path
import json,sys,subprocess,tempfile,math,os
from .research_workbench import manifest
from .market_match import norm,contains,model_tokens
from .ocr_candidates90 import clean,candidate
REFERENCE=Path(__file__).resolve().parents[1]/'examples'/'real_photos'/'observations.json'

def native(uploads):
    base=manifest(uploads)
    if sys.platform!='darwin':raise ValueError('Apple Vision dostępne tylko na macOS; na tym systemie nie uruchomiono OCR')
    from .device_check import swift_path
    swift=swift_path()
    if swift is None:raise ValueError('Brak lokalnego Swift. Niczego nie instaluję.')
    with tempfile.TemporaryDirectory(prefix='jarvis-vision-') as tmp:
        root=Path(tmp); names={};args=[]
        for i,(name,blob) in enumerate(uploads):
            from .intake import image_type
            p=root/(str(i)+image_type(blob));p.write_bytes(blob);names[p.name]=name;args.append(str(p))
        try:
            run=subprocess.run([str(swift),str(Path(__file__).with_name('vision_text.swift')),*args],capture_output=True,timeout=180,check=True)
            if len(run.stdout)>2_000_000:raise ValueError('Za duży wynik OCR')
            payload=json.loads(run.stdout)
            for row in payload:row['file']=names[row['file']]
        except (OSError,subprocess.SubprocessError,KeyError,TypeError,json.JSONDecodeError):raise ValueError('Odczyt Vision nieudany. Brak zapisu do katalogu.') from None
    return suggest(base,payload)

def suggest(base,payload,reference=None):
    refs=json.loads(REFERENCE.read_text()) if reference is None else reference
    if not isinstance(payload,list) or len(payload)!=len(base):raise ValueError('Brak wyniku dla każdego pliku')
    byname={r['file']:r for r in base};seen=set();out=[]
    for r in payload:
        if not isinstance(r,dict) or set(r)-{'file','lines','error'} or 'file' not in r or r['file'] not in byname or r['file'] in seen or not isinstance(r.get('lines'),list) or len(r['lines'])>1000:raise ValueError('Nieprawidłowy wynik OCR')
        seen.add(r['file']);lines=[]
        for line in r['lines']:
            if not isinstance(line,dict) or not isinstance(line.get('text'),str) or len(line['text'])>500 or type(line.get('confidence')) not in (int,float) or not math.isfinite(line['confidence']) or not 0<=line['confidence']<=1:raise ValueError('Nieprawidłowy tekst OCR')
            if line['confidence']>=0.5:lines.append(line['text'])
        text=' '.join(lines);match_text=clean(text);t=set(match_text.split());matches=[]
        for ref in refs:
            tokens=model_tokens(ref['casting'])
            if not tokens or not all(x in t for x in tokens):continue
            # Distinct text, not image color inference or a similarity percentage.
            series=contains(match_text,ref['series']) or contains(match_text,ref['series'].removeprefix('HW '))
            marks=bool(ref['markings']) and any(contains(match_text,m) for m in ref['markings'].split())
            code=bool(ref['code_candidate']) and contains(match_text,ref['code_candidate'])
            if code or series or marks:matches.append((ref,code,series,marks))
        strong=[m for m in matches if m[1] or m[2]]
        if strong:matches=strong
        item=dict(byname[r['file']]);reason='Brak jednoznacznego kandydata z lokalnej listy'
        if len(matches)==1 and not r.get('error'):
            ref,code,series,marks=matches[0]
            for k in ('casting','series','series_no','color','markings','year_candidate','code_candidate'):item[k]=ref[k]
            item['notes']='Kandydat z lokalnej listy po OCR. Sprawdź kolor, serię, kod i stan; kolor nie został rozpoznany przez OCR.'
            reason='Jeden kandydat tekstowy, wymaga ręcznego potwierdzenia'
        elif not matches and not r.get('error') and not any(model_tokens(ref['casting']) and all(x in t for x in model_tokens(ref['casting'])) and norm(ref['casting'])!='82 toyota supra' for ref in refs):
            guess=candidate(lines)
            if guess:
                item.update(guess);reason='Kandydat nazwy z OCR, wydanie niepotwierdzone'
        if r.get('error'):reason='Błąd odczytu pliku';item=dict(byname[r['file']])
        out.append(dict(observation=item,reason=reason,text=text,candidates=len(matches)))
    return out
