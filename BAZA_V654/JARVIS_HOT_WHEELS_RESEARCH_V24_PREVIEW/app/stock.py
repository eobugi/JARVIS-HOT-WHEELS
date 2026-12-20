"""EBAY08: one physical unit per unique SKU, atomic lot intake and local status."""
from .profit import money
from .search import iso
from decimal import Decimal
from dataclasses import asdict
import json

def cents(x): return int(money(x)*100)
def eur(x): return str((Decimal(x)/100).quantize(Decimal('0.01')))
def label(v):
    if not isinstance(v,str) or not v.strip() or v!=v.strip(): raise ValueError('Wymagany identyfikator/źródło')
    return v
class Stock:
    def __init__(self,catalog):
        self.catalog=catalog; self.db=catalog.db
        self.db.executescript('''CREATE TABLE IF NOT EXISTS purchases (lot_id TEXT PRIMARY KEY, source TEXT NOT NULL, purchased_on TEXT NOT NULL, total INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS units (sku TEXT PRIMARY KEY REFERENCES cars(sku), lot_id TEXT NOT NULL REFERENCES purchases(lot_id), cost INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('stock','draft','listed','sold')), listing_id TEXT UNIQUE, listed_on TEXT);
        CREATE TABLE IF NOT EXISTS drafts (sku TEXT PRIMARY KEY REFERENCES units(sku), payload TEXT NOT NULL);''')
    def receive(self,lot_id,source,purchased_on,purchase,inbound,other,skus):
        label(lot_id);label(source);iso(purchased_on)
        if not isinstance(skus,list) or not skus or len(set(skus))!=len(skus): raise ValueError('Każda sztuka wymaga osobnego SKU')
        for sku in skus: self.catalog.get(sku)
        total=sum(cents(x) for x in (purchase,inbound,other)); base,rem=divmod(total,len(skus))
        with self.db:
            self.db.execute('INSERT INTO purchases VALUES (?,?,?,?)',(lot_id,source,purchased_on,total))
            self.db.executemany("INSERT INTO units VALUES (?,?,?,'stock',NULL,NULL)",[(s,lot_id,base+(i<rem)) for i,s in enumerate(sorted(skus))])
        return self.all()
    def all(self):
        return [dict(sku=s,lot_id=l,cost_eur=eur(c),status=t,listing_id=i,listed_on=d) for s,l,c,t,i,d in self.db.execute('SELECT * FROM units ORDER BY sku')]
    def get(self,sku):
        row=next((x for x in self.all() if x['sku']==sku),None)
        if row is None: raise ValueError('Brak sztuki w magazynie')
        return row
    def draft(self,sku,price,price_source,condition_note_de,reviewed):
        from .drafts import make_draft
        draft=make_draft(self.catalog.get(sku),price,price_source,condition_note_de,reviewed)
        with self.db:
            if self.db.execute("UPDATE units SET status='draft' WHERE sku=? AND status IN ('stock','draft')",(sku,)).rowcount!=1: raise ValueError('Sztuka niedostępna')
            self.db.execute('INSERT INTO drafts VALUES (?,?) ON CONFLICT(sku) DO UPDATE SET payload=excluded.payload',(sku,json.dumps(draft,ensure_ascii=False)))
        return draft
    def drafts(self):
        return [json.loads(r[0]) for r in self.db.execute("SELECT d.payload FROM drafts d JOIN units u USING(sku) WHERE u.status='draft' ORDER BY sku")]
    def record_listed(self,sku,listing_id,listed_on,confirmation):
        if confirmation!='RECORD_EXISTING_LISTING': raise ValueError('Tylko ręczny zapis istniejącej oferty')
        label(listing_id);iso(listed_on)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stock_events'").fetchone():
                latest=self.db.execute('SELECT MAX(event_on) FROM stock_events WHERE sku=?',(sku,)).fetchone()[0]
                received=self.db.execute('SELECT event_on FROM stock_returns WHERE new_sku=?',(sku,)).fetchone()
                if (latest and listed_on<latest) or (received and listed_on<received[0]): raise ValueError('Data przed korektą lub przyjęciem zwrotu')
            if self.db.execute("UPDATE units SET status='listed',listing_id=?,listed_on=? WHERE sku=? AND status='draft' AND EXISTS (SELECT 1 FROM purchases p WHERE p.lot_id=units.lot_id AND p.purchased_on<=?)",(listing_id,listed_on,sku,listed_on)).rowcount!=1: raise ValueError('Nieprawidłowy stan lub data')
