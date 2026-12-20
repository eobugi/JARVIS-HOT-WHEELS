"""Local physical storage locations; never changes stock or eBay status."""
import re
from datetime import datetime, timezone

class Locations:
    def __init__(self, stock):
        self.stock=stock; self.db=stock.db
        self.db.execute('CREATE TABLE IF NOT EXISTS storage_locations (sku TEXT PRIMARY KEY REFERENCES units(sku), location TEXT NOT NULL, updated_at TEXT NOT NULL)')
    def assign(self, skus, location, confirmed):
        if confirmed is not True: raise ValueError('Potwierdź fizyczne rozmieszczenie')
        if not isinstance(skus,list) or not 1<=len(skus)<=1000 or len(set(skus))!=len(skus): raise ValueError('Wybierz unikalne SKU')
        if not isinstance(location,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._/-]{0,39}',location) or location!=location.strip(): raise ValueError('Oznaczenie półki: 1 do 40 znaków, litery ASCII, cyfry, spacje, ._/ i myślnik')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for sku in skus:
                row=self.db.execute('SELECT status FROM units WHERE sku=?',(sku,)).fetchone()
                if not row or row[0]=='sold': raise ValueError('Sztuka nie znajduje się w aktywnym magazynie')
            stamp=datetime.now(timezone.utc).isoformat()
            self.db.executemany('INSERT INTO storage_locations VALUES (?,?,?) ON CONFLICT(sku) DO UPDATE SET location=excluded.location,updated_at=excluded.updated_at',[(s,location,stamp) for s in skus])
    def rows(self, query='', location=''):
        q=query.casefold(); loc=location.casefold(); result=[]
        locations=dict(self.db.execute('SELECT sku,location FROM storage_locations'))
        names={c.sku:c.name for c in self.stock.catalog.all()}
        for u in self.stock.all():
            if u['status']=='sold':continue
            place=locations.get(u['sku'],'')
            if q and q not in (u['sku']+' '+names[u['sku']]+' '+u['lot_id']).casefold():continue
            if loc and loc!=place.casefold():continue
            result.append({**u,'name':names[u['sku']],'location':place})
        return sorted(result,key=lambda r:(not bool(r['location']),r['location'].casefold(),r['sku']))
