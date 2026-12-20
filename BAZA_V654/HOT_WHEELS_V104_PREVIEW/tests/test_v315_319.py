import json, tempfile, unittest, subprocess, sys
from pathlib import Path
from datetime import date,timedelta
from test_v61 import lot,row,packet,DAY,COST,S
from test_v150_154 import LotSetup as _LotSetup,NOW
from jarvis_hw import fresh_valuation_v319 as f

def sale(i,age,price='10.00',**kw):
    return row(i,sold_date=(date.fromisoformat(DAY)-timedelta(days=age)).isoformat(),item_eur=price,**kw)
class V315(unittest.TestCase):
    def test_boundaries(self):
        for age,band in [(0,'recent_7'),(7,'recent_7'),(8,'supplement_8_30'),(30,'supplement_8_30'),(31,'history_31_90'),(90,'history_31_90'),(91,'older_than_90')]:
            self.assertEqual(f.age_band(sale(1,age)['sold_date'],DAY),band)
    def test_future(self):
        with self.assertRaises(ValueError):f.age_band('2026-12-11',DAY)
class V316(unittest.TestCase):
    def test_duplicates(self):
        l=lot();p=packet(l,[sale(1,1)]);r=f.coverage(l,[p,p],DAY);self.assertEqual(r['priced'],0);self.assertEqual([x['reason'] for x in r['excluded']],['repeated_listing']*2)
    def test_history(self):
        l=lot();r=f.coverage(l,[packet(l,[sale(1,31),sale(2,90),sale(3,91)])],DAY);self.assertEqual(r['priced'],0);self.assertEqual(len(r['historical_only']),2);self.assertEqual(r['excluded'][-1]['reason'],'older_than_90')
    def test_tamper(self):
        l=lot();p=packet(l,[sale(1,1)]);p['rows'][0]['item_eur']='100';self.assertRaises(ValueError,f.coverage,l,[p],DAY)
    def test_unknown_price(self):
        l=lot();self.assertRaises(ValueError,packet,l,[sale(1,1,price='')])
    def test_foreign(self):
        l=lot();self.assertRaises(ValueError,packet,l,[sale(1,1,url='https://www.ebay.com/itm/123456780001')])
class V317(unittest.TestCase):
    def calc(self,rows):
        l=lot();return f.coverage(l,[packet(l,rows)],DAY)
    def test_recent_first(self):
        r=self.calc([sale(1,1,'10'),sale(2,2,'12'),sale(3,7,'14'),sale(4,8,'100')]);a=r['rows'][0];self.assertEqual(a['observed_item_eur']['median'],'12.00');self.assertEqual(a['basis'],'recent_7');self.assertEqual(a['unused_supplement_ids'],['123456780004'])
    def test_supplement(self):
        a=self.calc([sale(1,1),sale(2,8),sale(3,30)])['rows'][0];self.assertEqual(a['basis'],'mixed_30');self.assertEqual(a['samples'],3)
    def test_supplement_only(self):
        a=self.calc([sale(1,8),sale(2,9),sale(3,30)])['rows'][0];self.assertEqual(a['basis'],'supplement_only_30')
    def test_insufficient(self):
        a=self.calc([sale(1,1),sale(2,30),sale(3,31)])['rows'][0];self.assertEqual(a['basis'],'insufficient');self.assertIsNone(a['observed_item_eur']);self.assertEqual(a['missing_sales'],1)
class V318(unittest.TestCase):
    def test_profit_uses_fresh_only(self):
        l=lot();r=f.plan(l,[packet(l,[sale(1,1),sale(2,2),sale(3,7),sale(4,8,'100'),sale(5,31,'200')])],DAY,COST,[S]);self.assertEqual(r['scenarios'][0]['forecast']['gross_eur'],'20.00');self.assertFalse(r['automatic_bid'])
    def test_no_current_data(self):
        l=lot();r=f.plan(l,[packet(l,[sale(i,31) for i in range(1,4)])],DAY,COST,[S]);self.assertIsNone(r['scenarios'][0]['partial_scenario_ceiling_eur']);self.assertFalse(r['purchase_approved'])
class V319(_LotSetup):
    def test_bound_costs(self):
        p=packet(self.lot,[sale(i,i) for i in range(1,4)]);r=f.auction_estimate(self.link,self.ev,self.lot,[p],NOW,self.cost,[S]);self.assertEqual(r['costs']['purchase'],'40');self.assertEqual(r['costs']['inbound'],'5');self.assertEqual(r['coverage']['priced'],2);self.assertFalse(r['purchase_approved'])
    def test_self(self):
        p=packet(self.lot,[sale(1,1,url='https://www.ebay.de/itm/'+self.link['listing_id'])]);self.assertRaises(ValueError,f.auction_estimate,self.link,self.ev,self.lot,[p],NOW,self.cost,[S])
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'lot.json').write_text(json.dumps(self.lot));r=subprocess.run([sys.executable,'-B','-m','jarvis_hw.fresh_valuation_v319','coverage',str(p/'lot.json'),'--as-of',DAY,'--out',str(p/'out.json')],capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads((p/'out.json').read_text())['unpriced'],3)
