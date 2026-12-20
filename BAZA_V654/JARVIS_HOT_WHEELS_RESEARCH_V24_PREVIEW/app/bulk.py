"""EBAY09: review bundles, explicit draft-only template mapping, never upload."""
import csv,json,io
from pathlib import Path
from hashlib import sha256
from .identify import photo_evidence

def selected(stock,skus):
    if not isinstance(skus,list) or not skus or len(set(skus))!=len(skus): raise ValueError('Wybierz unikalne SKU')
    available={x['sku']:x for x in stock.drafts()}; out=[]
    for s in skus:
        if s not in available: raise ValueError('Brak aktywnego szkicu '+s)
        d=available[s]
        if photo_evidence([x['path'] for x in d['photos']])!=d['photos']: raise ValueError('Zdjęcia zmieniły się')
        out.append(d)
    return out

def export_review(stock,skus,path):
    drafts=selected(stock,skus)
    with Path(path).open('x',encoding='utf-8') as f: json.dump({'kind':'LOCAL_REVIEW_NOT_UPLOAD','publish_permitted':False,'drafts':drafts},f,ensure_ascii=False,indent=2)
    return len(drafts)

def export_template(stock,skus,template,config,path):
    # Account-specific draft template is supplied and explicitly mapped by operator.
    raw=Path(template).read_bytes()
    if config['confirmation']!='REVIEWED_EBAY_DRAFT_TEMPLATE' or sha256(raw).hexdigest()!=config['sha256']: raise ValueError('Niezweryfikowana wersja szablonu')
    delim=config['delimiter']
    if delim not in (',',';','\t'): raise ValueError('Separator')
    rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig')),delimiter=delim))
    idx=config['header_index']
    if type(idx) is not int or not 0<=idx<len(rows): raise ValueError('Nagłówek')
    if any(any(c.lstrip().startswith(('=','+','-','@')) for c in r) for r in rows[:idx+1]): raise ValueError('Niebezpieczne metadane CSV')
    headers=rows[idx]; mapping=config['mapping']; constants=config.get('constants',{})
    if len(set(headers))!=len(headers) or not all(headers) or any(any(c.strip() for c in r) for r in rows[idx+1:]): raise ValueError('Szablon musi być pusty i mieć unikalne kolumny')
    if set(mapping)!= {'sku','title','description','price_eur','quantity'} or len(set(mapping.values()))!=len(mapping) or not set(mapping.values())|set(constants)<=set(headers) or set(mapping.values())&set(constants): raise ValueError('Nieprawidłowe mapowanie')
    # Refuse action fields unless deliberately blank; no add/revise/publish operations.
    if any('action' in k.casefold() or 'aktion' in k.casefold() for k in list(mapping.values())+list(constants)): raise ValueError('Kolumna akcji nieobsługiwana')
    if constants: raise ValueError('Stałe konta/kategorii nieobsługiwane w prototypie')
    out=[]
    for d in selected(stock,skus):
        row={h:'' for h in headers}
        for field,col in mapping.items():
            v=str(d[field]);
            if v.lstrip().startswith(('=','+','-','@')) or '\x00' in v: raise ValueError('Niebezpieczne pole CSV')
            row[col]=v
        out.append([row[h] for h in headers])
    with Path(path).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=delim);w.writerows(rows[:idx+1]);w.writerows(out)
    return {'rows':len(out),'status':'TEMPLATE_MAPPED_NOT_EBAY_VALIDATED','publish_permitted':False}
