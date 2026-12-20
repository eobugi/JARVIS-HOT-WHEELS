"""EBAY10: local observed sales ledger, no polling; per-unit allocated actual costs."""
from .stock import cents,eur,label
from .search import iso
from .comps import Comparisons
class Monitor:
    def __init__(self,stock):
        self.stock=stock;self.db=stock.db
        self.db.executescript('''CREATE TABLE IF NOT EXISTS sales (line_id TEXT PRIMARY KEY, sku TEXT UNIQUE NOT NULL REFERENCES units(sku), sold_on TEXT NOT NULL, source TEXT NOT NULL, gross INTEGER NOT NULL, fees INTEGER NOT NULL, shipping INTEGER NOT NULL, packing INTEGER NOT NULL, other INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS listing_observations (observation_id TEXT PRIMARY KEY, sku TEXT NOT NULL REFERENCES units(sku), observed_on TEXT NOT NULL, source TEXT NOT NULL, item_price INTEGER NOT NULL, shipping INTEGER NOT NULL, UNIQUE(sku,observed_on));
        CREATE TABLE IF NOT EXISTS adjustments (adjustment_id TEXT PRIMARY KEY, line_id TEXT NOT NULL REFERENCES sales(line_id), event_on TEXT NOT NULL, source TEXT NOT NULL, refund INTEGER NOT NULL, fee_credit INTEGER NOT NULL, other INTEGER NOT NULL);''')
    def sale(self,line_id,sku,sold_on,source,item_revenue,buyer_shipping,fees,shipping,packing,other,confirmation):
        if confirmation!='RECORD_ACTUAL_SALE': raise ValueError('Wymagane potwierdzenie faktycznej sprzedaży')
        label(line_id);label(source);iso(sold_on)
        gross=cents(item_revenue)+cents(buyer_shipping); costs=[cents(x) for x in (fees,shipping,packing,other)]
        with self.db:
            if self.db.execute("UPDATE units SET status='sold' WHERE sku=? AND status='listed' AND listed_on<=?",(sku,sold_on)).rowcount!=1: raise ValueError('Brak wystawionej sztuki lub zła data')
            self.db.execute('INSERT INTO sales VALUES (?,?,?,?,?,?,?,?,?)',(line_id,sku,sold_on,source,gross,*costs))
    def adjustment(self,adjustment_id,line_id,event_on,source,refund,fee_credit,other):
        label(adjustment_id);label(source);iso(event_on); r,f,o=map(cents,(refund,fee_credit,other))
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            sale=self.db.execute('SELECT sold_on,gross,fees FROM sales WHERE line_id=?',(line_id,)).fetchone()
            if not sale or event_on<sale[0]: raise ValueError('Nieznana sprzedaż lub data')
            prior=self.db.execute('SELECT COALESCE(SUM(refund),0),COALESCE(SUM(fee_credit),0) FROM adjustments WHERE line_id=?',(line_id,)).fetchone()
            if prior[0]+r>sale[1] or prior[1]+f>sale[2]: raise ValueError('Korekta przekracza wpływ lub opłaty')
            self.db.execute('INSERT INTO adjustments VALUES (?,?,?,?,?,?,?)',(adjustment_id,line_id,event_on,source,r,f,o))
    def observe_listing(self,observation_id,sku,observed_on,source,item_price,shipping):
        label(observation_id);label(source);iso(observed_on)
        price,ship=cents(item_price),cents(shipping)
        if price<=0: raise ValueError('Cena dodatnia')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            unit=self.stock.get(sku)
            if unit['status']!='listed' or observed_on<unit['listed_on']: raise ValueError('Brak aktywnej sztuki lub zła data')
            self.db.execute('INSERT INTO listing_observations VALUES (?,?,?,?,?,?)',(observation_id,sku,observed_on,source,price,ship))
    def report(self,as_of,synthetic=False):
        day=iso(as_of); rows=[]; total=0
        for line,sku,sold,source,gross,fees,ship,pack,other,cost in self.db.execute('SELECT s.*,u.cost FROM sales s JOIN units u USING(sku) WHERE sold_on<=? ORDER BY line_id',(as_of,)):
            r,f,o=self.db.execute('SELECT COALESCE(SUM(refund),0),COALESCE(SUM(fee_credit),0),COALESCE(SUM(other),0) FROM adjustments WHERE line_id=? AND event_on<=?',(line,as_of)).fetchone()
            
            returned=0
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stock_returns'").fetchone():
                row=self.db.execute('SELECT cost FROM stock_returns WHERE line_id=? AND event_on<=?',(line,as_of)).fetchone()
                returned=row[0] if row else 0
            net=gross-r-fees+f-ship-pack-other-o-cost+returned;total+=net
            rows.append({'line_id':line,'sku':sku,'sold_on':sold,'source':source,'gross_eur':eur(gross),'refund_eur':eur(r),'cost_eur':eur(cost-returned),'returned_cost_eur':eur(returned),'profit_eur':eur(net)})
        active=[]; cs=Comparisons(self.stock.catalog)
        for unit in self.stock.all():
            if unit['status']!='listed' or unit['listed_on']>as_of: continue
            comparison=cs.summarize(unit['sku'],as_of,90,synthetic)
            obs=self.db.execute('SELECT observed_on,source,item_price,shipping FROM listing_observations WHERE sku=? AND observed_on<=? ORDER BY observed_on DESC LIMIT 1',(unit['sku'],as_of)).fetchone()
            latest={'observed_on':obs[0],'source':obs[1],'item_price_eur':eur(obs[2]),'shipping_eur':eur(obs[3]),'age_days':(day-iso(obs[0])).days} if obs else None
            active.append({**unit,'last_observed_own_price':latest,'days_listed':(day-iso(unit['listed_on'])).days,'active_comparisons':comparison['active'],'sold_comparisons':comparison['sold']})
        return {'as_of':as_of,'recorded_profit_before_tax_eur':eur(total),'sales':rows,'currently_listed':active,'stock_current_not_historical':self.stock.all(),'warning':'Ręczne dane; zwrot magazynowy wymaga osobnego potwierdzenia; brak księgowości podatkowej i aktualizacji na żywo.'}
