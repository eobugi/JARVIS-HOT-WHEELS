import unittest,tempfile,json
from pathlib import Path
from app.product_research_review import prepare,reviewed,export_report
from app.ui import Data,UI
from test_product_research_clip import LAND,CHEVY,sample
class ReviewTests(unittest.TestCase):
    def test_selectable(self):
        r=prepare(sample(),'GRX22'); self.assertEqual(len(r['rows']),11);self.assertTrue(r['germany_only']);self.assertTrue(r['rows'][1]['code_in_title']);self.assertEqual([x['index'] for x in r['rows'] if x['blocked']],[4,5,7,8,9]);self.assertEqual(r['selectable'],6)
    def test_selected(self):
        r=reviewed(sample(),'GRX22',None,['2','10'],True);self.assertEqual(r['quantity'],2);self.assertEqual(r['weighted_mean_item_eur'],'4.53');self.assertEqual(r['weighted_mean_shipping_eur'],'4.63');self.assertFalse(r['approved_for_pricing'])
    def test_chevy(self):
        r=reviewed(sample(CHEVY,False),'',None,['1','2'],True);self.assertEqual(r['weighted_mean_item_eur'],'4.17');self.assertFalse(r['germany_only']);self.assertEqual(r['weighted_mean_shipping_eur'],'0.70')
    def test_blocks(self):
        for sel in (['4'],['8'],['2','2'],['0'],['12'],[]):
            with self.assertRaises(ValueError):reviewed(sample(),'GRX22',None,sel,True)
        with self.assertRaises(ValueError):reviewed(sample(),'GRX22',None,['2'],False)
    def test_duplicate_all_blocked(self):
        r=prepare(sample([LAND[1]]*2),'GRX22');self.assertEqual(r['selectable'],0)
    def test_inconsistent_revenue(self):
        s=sample([LAND[1]]).replace('1\n4,13 €','1\n5,13 €');self.assertTrue(prepare(s,'GRX22')['rows'][0]['blocked'])
    def test_export_privacy(self):
        r=reviewed('Hallo PRIVATE_ACCOUNT!\n'+sample(),'GRX22',None,['2'],True); data=export_report(r);self.assertNotIn(b'PRIVATE_ACCOUNT',data);self.assertEqual(json.loads(data)['weighted_mean_item_eur'],'4.13')
    def test_ui(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);d=Data(p/'db',p/'photos')
            try:
                ui=UI(d,'x'); f={'research_text':[sample()],'code':['GRX22'],'row':['2','10'],'confirmed':['yes']}; path,msg,html=ui.action('product-research-clip',f,[]);self.assertIn('Oblicz średnią wybranych',html);self.assertIn('Wykluczono',html);path,msg,html=ui.action('product-research-review',f,[]);self.assertIn('4.53',html);self.assertEqual(ui.action('product-research-export',f,[])[0],'download');self.assertFalse(d.comps.all())
            finally:d.close()
    def test_aggregate_weighted(self):
        s=sample().replace('1\n4,13 €','3\n12,39 €');r=reviewed(s,'GRX22',None,['2','10'],True);self.assertEqual(r['quantity'],4);self.assertEqual(r['weighted_mean_item_eur'],'4.33');self.assertFalse(r['independent_listing_ids'])
    def test_catalog_conflict(self):
        from app.catalog import Car
        car=Car('HW001','Land Cruiser','Toyota Land Cruiser 80','Hot Wheels','HW Hot Trucks','2021','GRX22','7/10','grey','sealed','new',(),'test','confirmed')
        with self.assertRaises(ValueError):prepare(sample(),'JDY86',car)
        r=prepare(sample(),'GRX22',car);self.assertTrue(r['rows'][7]['blocked'])
