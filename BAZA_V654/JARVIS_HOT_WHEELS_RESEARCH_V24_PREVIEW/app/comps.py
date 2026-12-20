"""EBAY04: manually documented comparisons; exact identity + state, no inference from asking prices."""
from dataclasses import dataclass,asdict
from statistics import median
from datetime import date
import json
from .profit import money,signed_round
from .search import valid_source,iso,listing_key

@dataclass(frozen=True)
class Comp:
    record_id: str
    sku: str
    match_key: str
    kind: str
    item_price: str
    shipping: str
    currency: str
    event_date: str
    source_url: str
    evidence: str
    source_note: str
    def __post_init__(self):
        if not all(isinstance(v,str) and v.strip() for v in (self.record_id,self.sku,self.match_key,self.source_note)): raise ValueError('Brak identyfikacji lub źródła')
        if self.kind not in ('active','sold','ended_unsold','sold_price_unknown'): raise ValueError('Rodzaj')
        if self.evidence not in ('manual_listing','manual_product_research','authorized_export','synthetic'): raise ValueError('Rodzaj dowodu')
        if self.kind=='sold' and self.evidence=='manual_listing': raise ValueError('Sam status sprzedany nie potwierdza rzeczywistej ceny; użyj sold_price_unknown lub potwierdzonego źródła')
        if self.kind=='sold_price_unknown':
            if self.item_price or self.shipping: raise ValueError('Nieznana cena musi być pusta')
        else:
            money(self.item_price); money(self.shipping)
        if self.currency!='EUR': raise ValueError('Tylko EUR, bez niejawnego przeliczania')
        iso(self.event_date); valid_source(self.source_url)

class Comparisons:
    def __init__(self,catalog):
        self.catalog=catalog; self.db=catalog.db
        self.db.execute('CREATE TABLE IF NOT EXISTS comps (record_id TEXT PRIMARY KEY, sku TEXT NOT NULL REFERENCES cars(sku), payload TEXT NOT NULL)')
    def add_many(self,rows):
        rows=list(rows)
        # Same listing and event cannot inflate the sample via different record IDs.
        seen=set()
        for r in self.all()+rows:
            key=listing_key(r.source_url)
            if key is not None:
                group=(key,r.kind)
                if group in seen: raise ValueError('Powtórzone ogłoszenie i typ porównania')
                seen.add(group)
        for r in rows:
            if r.match_key!=self.catalog.get(r.sku).match_key(): raise ValueError('Inny wariant lub stan')
        with self.db:
            self.db.executemany('INSERT INTO comps VALUES (?,?,?)',[(r.record_id,r.sku,json.dumps(asdict(r),ensure_ascii=False)) for r in rows])
    def all(self): return [Comp(**json.loads(r[0])) for r in self.db.execute('SELECT payload FROM comps ORDER BY record_id')]
    def summarize(self,sku,as_of,max_age=90,synthetic=False):
        key=self.catalog.get(sku).match_key(); end=iso(as_of)
        if type(max_age) is not int or max_age<1: raise ValueError('Wiek danych')
        from .evidence_conflicts import conflicts
        all_rows=self.all(); issues=conflicts(all_rows)
        blocked={rid for issue in issues if issue['synthetic']==synthetic for rid in issue['records']}
        selected=[]; excluded=[]
        for r in all_rows:
            if r.match_key!=key: continue
            if r.record_id in blocked: excluded.append(r.record_id); continue
            if (r.evidence=='synthetic')!=synthetic or not 0<=(end-iso(r.event_date)).days<=max_age: excluded.append(r.record_id); continue
            # Real sold records without an individual listing key cannot safely count as separate sales.
            if r.kind=='sold' and not synthetic and listing_key(r.source_url) is None: excluded.append(r.record_id); continue
            selected.append(r)
        result={'sku':sku,'as_of':as_of,'max_age_days':max_age,'synthetic':synthetic,'excluded':excluded,'conflicts':[x for x in issues if x['synthetic']==synthetic and any(r.match_key==key and r.record_id in x['records'] for r in all_rows)]}
        for kind in ('active','sold','ended_unsold','sold_price_unknown'):
            rows=[r for r in selected if r.kind==kind]; prices=[money(r.item_price) for r in rows if r.item_price]; totals=[money(r.item_price)+money(r.shipping) for r in rows if r.item_price]
            result[kind]={'count':len(rows),'min_item_eur':min(prices) if prices else None,'median_item_eur':signed_round(median(prices)) if prices else None,'max_item_eur':max(prices) if prices else None,'median_total_eur':signed_round(median(totals)) if totals else None,'records':[asdict(r) for r in rows]}
        return result
    def import_file(self,path):
        from pathlib import Path
        rows=json.loads(Path(path).read_text(encoding='utf-8-sig'))
        if not isinstance(rows,list): raise ValueError('Oczekiwana lista')
        self.add_many([Comp(**r) for r in rows]); return len(rows)
