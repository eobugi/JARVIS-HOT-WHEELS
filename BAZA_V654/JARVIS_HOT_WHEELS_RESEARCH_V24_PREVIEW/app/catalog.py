"""EBAY01: local, manually curated catalog. Never merge by name."""
import csv, json, sqlite3
from dataclasses import dataclass, asdict, fields
from pathlib import Path

@dataclass(frozen=True)
class Car:
    sku: str
    name: str
    casting: str
    manufacturer: str
    series: str
    year: str
    product_code: str
    variant: str
    color: str
    package_condition: str
    car_condition: str
    photos: tuple
    source: str
    confidence: str

    def __post_init__(self):
        for f in fields(self):
            v=getattr(self,f.name)
            if f.name=='photos':
                if not isinstance(v,(list,tuple)) or any(not isinstance(p,str) or not p.strip() for p in v): raise ValueError('Nieprawidłowe zdjęcia')
                object.__setattr__(self,'photos',tuple(v))
            elif not isinstance(v,str) or v!=v.strip() or len(v)>2000: raise ValueError(f'Nieprawidłowe pole {f.name}')
        if not self.sku or not self.name or not self.source: raise ValueError('Wymagane SKU, nazwa, źródło')
        if self.confidence not in ('unknown','tentative','confirmed'): raise ValueError('Pewność identyfikacji')
        if self.year and (len(self.year)!=4 or not self.year.isascii() or not self.year.isdigit()): raise ValueError('Rok')
        if self.confidence=='confirmed' and not all((self.casting,self.manufacturer,self.series,self.year,self.product_code,self.variant,self.color,self.package_condition,self.car_condition)): raise ValueError('Potwierdzenie wymaga pełnej identyfikacji i stanu')

    def match_key(self):
        if self.confidence!='confirmed': raise ValueError('Najpierw potwierdź wariant i stan')
        return json.dumps([self.manufacturer,self.casting,self.series,self.year,self.product_code,self.variant,self.color,self.package_condition,self.car_condition],ensure_ascii=False,separators=(',',':'))

class Catalog:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.execute('CREATE TABLE IF NOT EXISTS cars (sku TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    def close(self): self.db.close()
    def add_many(self,cars):
        with self.db:
            self.db.executemany('INSERT INTO cars VALUES (?,?)',[(c.sku,json.dumps(asdict(c),ensure_ascii=False)) for c in cars])
    def get(self,sku):
        row=self.db.execute('SELECT payload FROM cars WHERE sku=?',(sku,)).fetchone()
        if row is None: raise ValueError('Nieznane SKU: '+sku)
        return Car(**json.loads(row[0]))
    def all(self): return [Car(**json.loads(r[0])) for r in self.db.execute('SELECT payload FROM cars ORDER BY sku')]
    def import_file(self,path):
        path=Path(path)
        if path.suffix=='.json': rows=json.loads(path.read_text(encoding='utf-8-sig'))
        elif path.suffix=='.csv':
            with path.open(encoding='utf-8-sig',newline='') as f:
                rows=list(csv.DictReader(f));
                for r in rows: r['photos']=json.loads(r['photos'])
        else: raise ValueError('Tylko JSON lub CSV')
        if not isinstance(rows,list): raise ValueError('Oczekiwana lista')
        cars=[Car(**r) for r in rows]; self.add_many(cars); return len(cars)
    def export_file(self,path):
        path=Path(path); rows=[asdict(c) for c in self.all()]
        if path.suffix=='.json':
            with path.open('x',encoding='utf-8') as f: json.dump(rows,f,ensure_ascii=False,indent=2)
        elif path.suffix=='.csv':
            # CSV is a machine roundtrip, not an Excel formula document. Reject dangerous values.
            for r in rows:
                r['photos']=json.dumps(r['photos'],ensure_ascii=False)
                if any(v.lstrip().startswith(('=','+','-','@')) or any(x in v for x in ('\r','\n','\t')) for v in r.values()): raise ValueError('Niebezpieczne pole CSV; użyj JSON')
            with path.open('x',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=[x.name for x in fields(Car)]); w.writeheader(); w.writerows(rows)
        else: raise ValueError('Tylko JSON lub CSV')
