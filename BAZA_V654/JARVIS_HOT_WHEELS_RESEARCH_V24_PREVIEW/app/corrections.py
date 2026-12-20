"""Audited local corrections. Returned unit gets a new SKU, preserving sales history."""
from dataclasses import replace,asdict
import json
from .stock import label
from .search import iso
from .identify import photo_evidence
class Corrections:
    def __init__(self,stock):
        self.stock=stock; self.db=stock.db
        self.db.executescript('''CREATE TABLE IF NOT EXISTS stock_events(event_id TEXT PRIMARY KEY,sku TEXT NOT NULL REFERENCES units(sku),event_on TEXT NOT NULL,kind TEXT NOT NULL,source TEXT NOT NULL,details TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS stock_returns(line_id TEXT PRIMARY KEY REFERENCES sales(line_id),new_sku TEXT UNIQUE NOT NULL REFERENCES units(sku),event_on TEXT NOT NULL,cost INTEGER NOT NULL);''')
    def withdraw(self,event_id,sku,event_on,source,confirmation):
        if confirmation!='CONFIRM_ALREADY_WITHDRAWN': raise ValueError('Potwierdź zakończenie oferty poza JARVIS')
        label(event_id);label(source);iso(event_on)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE'); u=self.stock.get(sku)
            if u['status']!='listed' or event_on<u['listed_on']: raise ValueError('Stan lub data')
            if self.db.execute('SELECT 1 FROM listing_observations WHERE sku=? AND observed_on>?',(sku,event_on)).fetchone(): raise ValueError('Data wcześniejsza od zapisanej obserwacji')
            self.db.execute('INSERT INTO stock_events VALUES (?,?,?,?,?,?)',(event_id,sku,event_on,'withdraw',source,json.dumps(u)))
            self.db.execute("UPDATE units SET status='stock',listing_id=NULL,listed_on=NULL WHERE sku=?",(sku,))
            self.db.execute('DELETE FROM drafts WHERE sku=?',(sku,))
            # Keep observation history as event snapshots; avoid stale active price on relisting.
            obs=self.db.execute('SELECT * FROM listing_observations WHERE sku=?',(sku,)).fetchall()
            self.db.execute('UPDATE stock_events SET details=? WHERE event_id=?',(json.dumps({'unit':u,'observations':obs}),event_id))
            self.db.execute('DELETE FROM listing_observations WHERE sku=?',(sku,))
    def returned(self,event_id,line_id,new_sku,event_on,source,confirmation):
        if confirmation!='CONFIRM_POSSESSION_FULL_REFUND': raise ValueError('Wymagany pełny zwrot pieniędzy i potwierdzony fizyczny powrót')
        for x in (event_id,line_id,new_sku,source): label(x)
        iso(event_on)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            s=self.db.execute('SELECT sku,sold_on,gross FROM sales WHERE line_id=?',(line_id,)).fetchone()
            if not s or event_on<s[1]: raise ValueError('Nieznana sprzedaż lub data')
            if self.db.execute('SELECT 1 FROM stock_returns WHERE line_id=?',(line_id,)).fetchone(): raise ValueError('Zwrot już przyjęty')
            refund=self.db.execute('SELECT COALESCE(SUM(refund),0) FROM adjustments WHERE line_id=? AND event_on<=?',(line_id,event_on)).fetchone()[0]
            if refund!=s[2]: raise ValueError('Najpierw zapisz pełny zwrot wpływu')
            old=self.stock.get(s[0]); c=self.stock.catalog.get(s[0]); cost=self.db.execute('SELECT cost FROM units WHERE sku=?',(s[0],)).fetchone()[0]
            if old['status']!='sold': raise ValueError('Nieprawidłowy stan')
            # Original evidence stays on old SKU. New SKU needs fresh photos/manual review before sale.
            new=replace(c,sku=new_sku,photos=(),confidence='unknown',source=source)
            self.db.execute('INSERT INTO cars VALUES (?,?)',(new_sku,json.dumps(asdict(new),ensure_ascii=False)))
            self.db.execute("INSERT INTO units VALUES (?,?,?,'stock',NULL,NULL)",(new_sku,old['lot_id'],cost))
            self.db.execute('INSERT INTO stock_returns VALUES (?,?,?,?)',(line_id,new_sku,event_on,cost))
            self.db.execute('INSERT INTO stock_events VALUES (?,?,?,?,?,?)',(event_id,s[0],event_on,'return',source,json.dumps({'line_id':line_id,'new_sku':new_sku,'cost':cost})))
    def events(self):
        return self.db.execute('SELECT * FROM stock_events ORDER BY event_on,event_id').fetchall()
