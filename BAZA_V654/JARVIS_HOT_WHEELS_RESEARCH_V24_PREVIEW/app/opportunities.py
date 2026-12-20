"""EBAY17: saved local watchlist, comparable forecasts, no polling or buying."""
import json
from dataclasses import asdict
from .search import Lot,listing_key
from .panel import assess,rank

class Opportunities:
    def __init__(self,catalog):
        self.catalog=catalog;self.db=catalog.db
        self.db.execute('CREATE TABLE IF NOT EXISTS opportunities (lot_id TEXT PRIMARY KEY,payload TEXT NOT NULL)')
    def all(self): return [Lot(**json.loads(p)) for p, in self.db.execute('SELECT payload FROM opportunities ORDER BY lot_id')]
    def add(self,text):
        if len(text)>1_000_000: raise ValueError('Za duży import')
        rows=json.loads(text)
        if not isinstance(rows,list) or not 1<=len(rows)<=100: raise ValueError('Lista 1 do 100 kolekcji')
        lots=[Lot(**r) for r in rows]
        if any(l.quantity>10000 or len(l.items)>1000 for l in lots): raise ValueError('Limit kolekcji')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); all_lots=self.all()+lots
            keys=[listing_key(l.url) for l in all_lots]
            if None in keys or len(set(keys))!=len(keys): raise ValueError('Wymagane unikalne bezpośrednie linki do ogłoszeń eBay')
            for l in lots:
                for sku in l.items:self.catalog.get(sku)
            self.db.executemany('INSERT INTO opportunities VALUES (?,?)',[(l.lot_id,json.dumps(asdict(l),ensure_ascii=False)) for l in lots])
        return len(lots)
    def delete(self,lot_id,confirmed):
        if confirmed is not True: raise ValueError('Potwierdź usunięcie obserwowanej okazji')
        with self.db:
            if self.db.execute('DELETE FROM opportunities WHERE lot_id=?',(lot_id,)).rowcount!=1: raise ValueError('Nieznana okazja')
    def evaluate(self,comps,costs,as_of,days,buyer_shipping='0',synthetic=False):
        return rank([assess(l,self.catalog,comps,costs,as_of,days,synthetic=synthetic,buyer_shipping=buyer_shipping) for l in self.all()])
