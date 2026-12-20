"""Local shipment records. No eBay calls; confirmed packages and auditable corrections."""
from .search import iso
from .stock import label
from datetime import datetime, timezone
class Dispatch:
    def __init__(self,stock):
        self.stock=stock; self.db=stock.db
        self.db.executescript('''CREATE TABLE IF NOT EXISTS dispatch (line_id TEXT PRIMARY KEY REFERENCES sales(line_id), sent_on TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS dispatch_packages (package_id TEXT PRIMARY KEY, sent_on TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS dispatch_package_lines (package_id TEXT NOT NULL REFERENCES dispatch_packages(package_id),line_id TEXT NOT NULL REFERENCES sales(line_id),PRIMARY KEY(package_id,line_id));
        CREATE TABLE IF NOT EXISTS dispatch_corrections (event_id TEXT PRIMARY KEY,line_id TEXT NOT NULL REFERENCES sales(line_id),old_date TEXT NOT NULL,new_date TEXT,reason TEXT NOT NULL,recorded_at TEXT NOT NULL);''')
    def rows(self):
        result=[]
        for line,sku,sold,gross,sent,place,refund,returned in self.db.execute('''SELECT s.line_id,s.sku,s.sold_on,s.gross,d.sent_on,l.location,COALESCE((SELECT SUM(a.refund) FROM adjustments a WHERE a.line_id=s.line_id),0),r.new_sku FROM sales s LEFT JOIN dispatch d USING(line_id) LEFT JOIN storage_locations l USING(sku) LEFT JOIN stock_returns r USING(line_id) ORDER BY s.sold_on,s.line_id'''):
            status='returned' if returned else 'sent' if sent else 'hold' if refund>=gross else 'pending'
            result.append(dict(line_id=line,sku=sku,name=self.stock.catalog.get(sku).name,sold_on=sold,sent_on=sent or '',location=place or '',status=status))
        return result
    def _validate_pending(self,lines,sent_on):
        iso(sent_on); rows={r['line_id']:r for r in self.rows()}
        if any(line not in rows or rows[line]['status']!='pending' or sent_on<rows[line]['sold_on'] for line in lines):raise ValueError('Sprzedaż niedostępna do wysyłki lub zła data')
    def mark_sent(self,line_id,sent_on,confirmed):
        if confirmed is not True:raise ValueError('Potwierdź rzeczywistą wysyłkę')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._validate_pending([line_id],sent_on)
            self.db.execute('INSERT INTO dispatch VALUES (?,?)',(line_id,sent_on))
    def mark_package(self,package_id,lines,sent_on,confirmed):
        if confirmed is not True:raise ValueError('Potwierdź rzeczywistą wspólną paczkę')
        label(package_id)
        if not isinstance(lines,list) or not 2<=len(lines)<=1000 or len(set(lines))!=len(lines):raise ValueError('Wybierz od 2 do 1000 różnych pozycji')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE');self._validate_pending(lines,sent_on)
            self.db.execute('INSERT INTO dispatch_packages VALUES (?,?)',(package_id,sent_on))
            self.db.executemany('INSERT INTO dispatch_package_lines VALUES (?,?)',[(package_id,l) for l in lines])
            self.db.executemany('INSERT INTO dispatch VALUES (?,?)',[(l,sent_on) for l in lines])
    def packages(self):
        return self.db.execute('SELECT p.package_id,p.sent_on,l.line_id,d.sent_on FROM dispatch_packages p JOIN dispatch_package_lines l USING(package_id) LEFT JOIN dispatch d USING(line_id) ORDER BY p.package_id,l.line_id').fetchall()
    def correct(self,event_id,line_id,new_date,reason,confirmed):
        if confirmed is not True:raise ValueError('Potwierdź lokalną korektę')
        label(event_id);label(reason)
        if new_date:iso(new_date)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row=self.db.execute('SELECT d.sent_on,s.sold_on,r.event_on FROM dispatch d JOIN sales s USING(line_id) LEFT JOIN stock_returns r USING(line_id) WHERE d.line_id=?',(line_id,)).fetchone()
            if not row or new_date==row[0] or (new_date and new_date<row[1]) or (row[2] and (not new_date or new_date>row[2])):raise ValueError('Nieprawidłowa korekta daty lub zwrot już przyjęty')
            self.db.execute('INSERT INTO dispatch_corrections VALUES (?,?,?,?,?,?)',(event_id,line_id,row[0],new_date or None,reason,datetime.now(timezone.utc).isoformat()))
            if new_date:self.db.execute('UPDATE dispatch SET sent_on=? WHERE line_id=?',(new_date,line_id))
            else:self.db.execute('DELETE FROM dispatch WHERE line_id=?',(line_id,))
    def history(self):
        return self.db.execute('SELECT * FROM dispatch_corrections ORDER BY recorded_at,event_id').fetchall()
