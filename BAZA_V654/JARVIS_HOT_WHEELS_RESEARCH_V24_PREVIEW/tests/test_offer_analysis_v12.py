import copy,tempfile,unittest
from pathlib import Path
from app import offer_analysis as oa,research_session as rs,unowned_lot as u,listing_clip as lc
from app.ui import Data,UI
from test_unowned_lot_v6 import lot,resolve
from test_research_portfolio import real_scope,DAY
from test_listing_clip_v11 import sample,URL

ID=URL.rsplit('/',1)[1]
class OfferAnalysisTests(unittest.TestCase):
    def setUp(self):
        l=lot();resolve(l['rows'][0]);resolve(l['rows'][1]);resolve(l['rows'][2],color='white');s=rs.start(l,True);self.s=rs.record(s,u.queue(l,True)[0]['identity'],real_scope(),['2','10'],True)
        self.cost=dict(other='0',fee_percent='10',fee_fixed_per_order='0',packing_per_order='.30',outbound_per_order='0',target_profit='0')
    def raw(self,**kw):return lc.selected_tsv(sample(**kw),DAY,[ID],True)
    def packet(self,**kw):
        args=dict(tsv=self.raw(),item_id=ID,session=self.s,as_of=DAY,quantity=None,shipping=None,cost_inputs=self.cost,days=90,sell='100',discount='0',confirmed=True);args.update(kw);return oa.create(**args)
    def test_partial(self):
        p=self.packet();c=p['coverage'];self.assertEqual((c['declared_quantity'],c['priced'],c['without_price']),(100,2,98));self.assertEqual(c['unit_purchase_cost'],'0.80');self.assertIsNone(c['full_collection_ceiling_eur']);self.assertEqual(p['snapshot']['assumptions']['costs']['purchase'],'69.99');self.assertEqual(p['snapshot']['assumptions']['costs']['inbound'],'10.00')
    def test_full_coverage(self):
        l=lot();resolve(l['rows'][0]);resolve(l['rows'][1]);l['rows'][2].update(status='duplicate',duplicate_of=l['rows'][0]['id'],evidence='Synthetic duplicate');l['rows'][3].update(status='not_car',evidence='Synthetic non-car');s=rs.start(l,True);s=rs.record(s,u.queue(l,True)[0]['identity'],real_scope(),['2','10'],True)
        c=self.packet(session=s,quantity=2,shipping='0')['coverage'];self.assertTrue(c['full_coverage']);self.assertEqual(c['without_price'],0);self.assertIsNotNone(c['full_collection_ceiling_eur'])
    def test_unresolved_even_if_count_covered(self):
        l=lot();resolve(l['rows'][0]);resolve(l['rows'][1]);s=rs.start(l,True);s=rs.record(s,u.queue(l,True)[0]['identity'],real_scope(),['2','10'],True)
        c=self.packet(session=s,quantity=2)['coverage'];self.assertEqual(c['without_price'],0);self.assertFalse(c['full_coverage']);self.assertIsNone(c['full_collection_ceiling_eur'])
    def test_roundtrip(self):
        p=self.packet();self.assertEqual(oa.load(oa.export(p)),p)
    def test_tamper(self):
        p=self.packet();p['coverage']['priced']=100;self.assertRaises(ValueError,oa.export,p)
    def test_tamper_source(self):
        p=self.packet();p['observation_tsv']=p['observation_tsv'].replace('69.99','49.99');self.assertRaises(ValueError,oa.export,p)
    def test_missing_shipping(self):
        raw=self.raw(ship='Abholung möglich');self.assertRaises(ValueError,self.packet,tsv=raw);self.assertEqual(self.packet(tsv=raw,shipping='0')['coverage']['confirmed_shipping'],'0.00')
    def test_shipping_override(self):
        c=self.packet(shipping='12')['coverage'];self.assertEqual((c['observed_shipping'],c['confirmed_shipping']),('10.00','12.00'))
    def test_unknown_quantity(self):
        raw=self.raw(title='Hot Wheels Konvolut OVP');self.assertRaises(ValueError,self.packet,tsv=raw);self.assertEqual(self.packet(tsv=raw,quantity=15)['coverage']['declared_quantity'],15)
    def test_inconsistent_quantity(self):self.assertRaises(ValueError,self.packet,quantity=2)
    def test_auction(self):self.assertRaises(ValueError,self.packet,tsv=self.raw(kind='5 Gebote'))
    def test_stale(self):self.assertRaises(ValueError,self.packet,as_of='2026-12-20')
    def test_confirmation(self):self.assertRaises(ValueError,self.packet,confirmed=False)
    def test_ui(self):
        with tempfile.TemporaryDirectory() as t:
            d=Data(Path(t)/'db',Path(t)/'photos');self.addCleanup(d.close);ui=UI(d,'x')
            raw=self.raw();f={'rows':[raw],'as_of':[DAY],'max_unit':['2'],'min_qty':['2'],'max_age':['7']};h=ui.action('finder-screen',f,[])[2];self.assertIn('offer-analysis-create',h)
            f.update({k:[v] for k,v in self.cost.items()});f.update(item_id=[ID],days=['90'],sell_percent=['100'],discount_percent=['0'],confirmed=['yes']);h=ui.action('offer-analysis-create',f,[rs.export(self.s)])[2];self.assertIn('98',h);self.assertIn('Brak dostępnego pułapu',h)
            b=oa.export(self.packet());self.assertIn('offer-analysis-load',ui.page('/lot-preview').decode());self.assertIn('98',ui.action('offer-analysis-load',{},[b])[2]);self.assertEqual(ui.action('offer-analysis-export',{'packet':[b.decode()]},[])[2],b);self.assertFalse(d.catalog.all());self.assertFalse(d.opportunities.all())
