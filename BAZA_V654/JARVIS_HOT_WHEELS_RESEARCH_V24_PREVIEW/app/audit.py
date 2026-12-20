"""EBAY19: read-only local integrity and business data consistency checks."""
import json,re
from hashlib import sha256
from pathlib import Path
from .catalog import Car
from .comps import Comp
from .search import listing_key

def inspect(db,photos):
    root=Path(photos).resolve(); problems=[]; warnings=[]; cars={}; photo_count=0; seen=set()
    def issue(code,ref):problems.append({'code':code,'ref':str(ref)})
    if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:issue('SQLITE_INTEGRITY','db')
    for r in db.execute('PRAGMA foreign_key_check'):issue('FOREIGN_KEY',r)
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for sku,payload in db.execute('SELECT sku,payload FROM cars'):
        try:
            c=Car(**json.loads(payload));cars[sku]=c
            if c.sku!=sku:issue('SKU_MISMATCH',sku)
            for p in c.photos:
                photo_count+=1;path=Path(p)
                if path.parent!=root or not re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',path.name) or path.is_symlink() or not path.is_file() or sha256(path.read_bytes()).hexdigest()!=path.stem:issue('PHOTO_INVALID',sku)
            if c.confidence!='confirmed':warnings.append({'code':'REVIEW_REQUIRED','ref':sku})
        except (ValueError,TypeError,OSError) as e:issue('CAR_INVALID',sku)
    if 'comps' in tables:
        for rid,sku,payload in db.execute('SELECT record_id,sku,payload FROM comps'):
            try:
                c=Comp(**json.loads(payload));key=listing_key(c.source_url)
                if c.record_id!=rid or c.sku!=sku or c.match_key!=cars[sku].match_key():issue('COMP_MISMATCH',rid)
                if key is None:warnings.append({'code':'COMPARISON_NO_INDIVIDUAL_ID','ref':rid})
                else:
                    pair=(key,c.kind)
                    if pair in seen:issue('COMP_DUPLICATE',rid)
                    seen.add(pair)
            except (ValueError,TypeError,KeyError):issue('COMP_INVALID',rid)
    if 'comps' in tables:
        from .evidence_conflicts import conflicts
        valid=[]
        for payload, in db.execute('SELECT payload FROM comps'):
            try:valid.append(Comp(**json.loads(payload)))
            except (ValueError,TypeError,KeyError):pass
        for c in conflicts(valid):warnings.append({'code':'COMP_CONFLICT_REVIEW','ref':c['listing_id']})
    if 'units' in tables:
        for sku,lot,cost,status,listing,listed_on in db.execute('SELECT * FROM units'):
            if type(cost) is not int or cost<0:issue('COST_INVALID',sku)
            if (status in ('listed','sold'))!=bool(listing and listed_on):issue('LISTING_STATUS',sku)
            if 'sales' in tables and (status=='sold')!=bool(db.execute('SELECT 1 FROM sales WHERE sku=?',(sku,)).fetchone()):issue('SALE_STATUS',sku)
            if status=='draft' and not db.execute('SELECT 1 FROM drafts WHERE sku=?',(sku,)).fetchone():issue('DRAFT_MISSING',sku)
        for lot,total in db.execute('SELECT lot_id,total FROM purchases'):
            units=db.execute('SELECT COALESCE(SUM(cost),0) FROM units WHERE lot_id=?',(lot,)).fetchone()[0]
            returned=db.execute('SELECT COALESCE(SUM(r.cost),0) FROM stock_returns r JOIN units u ON r.new_sku=u.sku WHERE u.lot_id=?',(lot,)).fetchone()[0] if 'stock_returns' in tables else 0
            if units-returned!=total:issue('LOT_COST_MISMATCH',lot)
    if 'drafts' in tables:
        for sku,payload in db.execute('SELECT sku,payload FROM drafts'):
            try:
                d=json.loads(payload)
                if d['sku']!=sku or d['publish_permitted'] is not False:issue('DRAFT_INVALID',sku)
                if [x['path'] for x in d['photos']]!=list(cars[sku].photos):issue('DRAFT_PHOTOS',sku)
                for p in d['photos']:
                    if Path(p['path']).stem!=p['sha256']:issue('DRAFT_PHOTO_HASH',sku)
            except (ValueError,TypeError,KeyError):issue('DRAFT_INVALID',sku)
    if 'dispatch' in tables:
        for line,sent,sold in db.execute('SELECT d.line_id,d.sent_on,s.sold_on FROM dispatch d LEFT JOIN sales s USING(line_id)'):
            try:
                from .search import iso
                if not sold or iso(sent)<iso(sold):issue('DISPATCH_DATE',line)
            except (ValueError,TypeError):issue('DISPATCH_DATE',line)
    if {'dispatch_packages','dispatch_package_lines'}<=tables:
        from .search import iso
        for pid,day,n in db.execute('SELECT p.package_id,p.sent_on,COUNT(l.line_id) FROM dispatch_packages p LEFT JOIN dispatch_package_lines l USING(package_id) GROUP BY p.package_id'):
            if n<2 or n>1000:issue('PACKAGE_SIZE',pid)
            try:
                iso(day)
                for sold, in db.execute('SELECT s.sold_on FROM dispatch_package_lines l JOIN sales s USING(line_id) WHERE l.package_id=?',(pid,)):
                    if iso(day)<iso(sold):issue('PACKAGE_DATE',pid)
            except (ValueError,TypeError):issue('PACKAGE_DATE',pid)
    if 'dispatch_corrections' in tables:
        from .search import iso
        for eid,old,new,reason,sold in db.execute('SELECT c.event_id,c.old_date,c.new_date,c.reason,s.sold_on FROM dispatch_corrections c LEFT JOIN sales s USING(line_id)'):
            try:
                if not reason.strip() or iso(old)<iso(sold) or (new is not None and (iso(new)<iso(sold) or new==old)):issue('DISPATCH_CORRECTION',eid)
            except (ValueError,TypeError,AttributeError):issue('DISPATCH_CORRECTION',eid)
    return {'read_only':True,'catalog_count':len(cars),'photo_references':photo_count,'errors':problems,'warnings':warnings,'ok':not problems}
