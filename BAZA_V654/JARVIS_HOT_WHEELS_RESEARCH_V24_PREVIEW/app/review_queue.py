"""EBAY23: deterministic, read-only work queue of physically stocked units."""
from pathlib import Path
from .identify import FIELDS
from hashlib import sha256
import re

def queue(stock,photo_dir,lot='',stage='all',page=1):
    if stage not in ('all','photos','review','ready') or type(page) is not int or page<1:raise ValueError('Nieprawidłowy filtr kolejki')
    root=Path(photo_dir).resolve();cars={c.sku:c for c in stock.catalog.all()}; rows=[]; counts={'photos':0,'review':0,'ready':0}
    for u in stock.all():
        if u['status']!='stock' or lot and u['lot_id']!=lot:continue
        c=cars[u['sku']];missing=[k for k in FIELDS if not getattr(c,k)]
        valid=bool(c.photos)
        for raw in c.photos:
            p=Path(raw)
            try:
                valid=valid and p.parent==root and not p.is_symlink() and p.is_file() and bool(re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',p.name)) and sha256(p.read_bytes()).hexdigest()==p.stem
            except OSError:valid=False
        step='photos' if not valid else 'review' if c.confidence!='confirmed' or missing else 'ready'
        counts[step]+=1
        if stage=='all' or stage==step:rows.append({'sku':c.sku,'name':c.name,'lot_id':u['lot_id'],'stage':step,'missing':missing,'photo_count':len(c.photos)})
    rows.sort(key=lambda r:({'photos':0,'review':1,'ready':2}[r['stage']],r['sku']))
    size=25
    return {'counts':counts,'total':len(rows),'page':page,'page_size':size,'pages':max(1,(len(rows)+size-1)//size),'rows':rows[(page-1)*size:page*size]}
