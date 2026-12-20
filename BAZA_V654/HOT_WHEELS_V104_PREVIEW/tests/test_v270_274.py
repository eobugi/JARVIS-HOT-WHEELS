"""Synthetic financial regression; never fetch a listing or send an alert."""
import unittest
from decimal import Decimal
from test_v61 import lot,row,packet,DAY,COST,S
from test_v150_154 import LotSetup,NOW
from test_v160_164 import HistoricalSetup
from test_v155_159 import envelope,decision,sale,DAY as HIST_DAY
from test_v71 import inputs,session,selection
from jarvis_hw import auction_valuation_v154 as auction,historical_valuation_v161 as historical,purchase_scenarios_v61 as scenarios,collection_compare_v68 as compare,budget_plan_v69 as budget,lot_session_v67 as sessions

class V270(LotSetup):
    def calc(self,ps):return auction.estimate(self.link,self.ev,self.lot,ps,NOW,self.cost,[S])
    def test_self(self):
        p=packet(self.lot,[row(url='https://www.ebay.de/itm/'+self.link['listing_id'])])
        with self.assertRaisesRegex(ValueError,'cannot be a sold comparison'):self.calc([p])
    def test_self_with_query(self):
        p=packet(self.lot,[row(url='https://www.ebay.de/itm/'+self.link['listing_id']+'?foo=bar')])
        with self.assertRaisesRegex(ValueError,'cannot be a sold comparison'):self.calc([p])
    def test_distinct(self):
        self.assertEqual(self.calc([packet(self.lot,[row(i) for i in range(1,4)])])['coverage']['priced'],2)

class V271(HistoricalSetup):
    def test_self(self):
        s=self.freeze();p=envelope(self.lot,[sale(url='https://www.ebay.de/itm/'+s['link']['listing_id'])]);d=decision(self.lot,p)
        with self.assertRaisesRegex(ValueError,'cannot be a sold comparison'):historical.evaluate(s,[d],HIST_DAY,self.cost,[S])
    def test_distinct(self):
        s=self.freeze();r=historical.evaluate(s,self.sales(),HIST_DAY,self.cost,[S]);self.assertEqual(r['coverage']['priced'],2);self.assertFalse(r['purchase_approved'])
    def test_no_evidence(self):
        s=self.freeze();self.assertIsNone(historical.evaluate(s,[],HIST_DAY,self.cost,[S])['scenarios'][0]['hypothetical_historical_ceiling_eur'])

class V272(unittest.TestCase):
    def calc(self,price='10.01',discount='50',**kw):
        l=lot();p=packet(l,[row(i,item_eur=price) for i in range(1,4)]);return scenarios.plan(l,[p],DAY,COST,[dict(S,discount_percent=discount,**kw)])['scenarios'][0]
    def test_floor(self):self.assertEqual(self.calc()['forecast']['gross_eur'],'10.00')
    def test_exact_cent(self):self.assertEqual(self.calc('10.02')['forecast']['gross_eur'],'10.02')
    def test_ceiling(self):self.assertEqual(self.calc()['partial_scenario_ceiling_eur'],'4.00')
    def test_invalid_scenario_type(self):
        with self.assertRaises(ValueError):scenarios.plan(lot(),[],DAY,COST,[None])
    def test_no_discount(self):self.assertEqual(self.calc(discount='0')['forecast']['gross_eur'],'20.02')

class V273(unittest.TestCase):
    def setup_session(self,price):
        i=inputs();i['packets'].append(packet(i['lot'],[row(1,item_eur=price)]));return sessions.create(i)
    def test_conflict_within_offer(self):
        s=self.setup_session('9');r=compare.compare([s]);self.assertEqual(r['conflicting_sales'],[dict(sale_id='123456780001',listing_ids=[s['listing_id']])]);self.assertFalse(r['purchase_approved'])
    def test_same_observation_not_conflict(self):self.assertEqual(compare.compare([self.setup_session('10')])['conflicting_sales'],[])
    def test_budget_refuses_conflict(self):
        s=self.setup_session('9')
        with self.assertRaisesRegex(ValueError,'Conflicting comparable evidence'):budget.plan([s],[selection(s)],'100',[])

class V274(unittest.TestCase):
    def test_reserved_sold_without_session(self):
        s=session()
        with self.assertRaisesRegex(ValueError,'Reserved purchase listing'):budget.plan([s],[selection(s)],'100',[dict(url=row()['url'],amount_eur='2')])
    def test_reserved_other(self):
        s=session();r=budget.plan([s],[selection(s)],'100',[dict(url='https://www.ebay.de/itm/555555555555',amount_eur='2')]);self.assertEqual(r['remaining_eur'],'81.00');self.assertFalse(r['purchase_approved'])
    def test_reserved_sold_alias(self):
        s=session()
        with self.assertRaisesRegex(ValueError,'Reserved purchase listing'):budget.plan([s],[selection(s)],'100',[dict(url=row()['url']+'?foo=bar',amount_eur='2')])
