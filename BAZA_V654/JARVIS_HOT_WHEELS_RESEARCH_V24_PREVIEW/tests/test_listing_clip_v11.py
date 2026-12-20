import unittest,tempfile
from pathlib import Path
from app import listing_clip as c,collection_finder as f
from app.ui import Data,UI
DAY='2026-12-08'
URL='https://www.ebay.de/itm/123456789012'
OTHER='https://www.ebay.de/itm/123456789013'

def sample(url=URL, title='Hot Wheels Konvolut 100 Stück OVP',price='EUR 69,99',ship='+ EUR 10,00 Versand',kind='Sofort-Kaufen'):
    return '\n'.join([url,title,price,ship,kind])

class ClipTests(unittest.TestCase):
    def test_fixed(self):
        r=c.preview(sample(),DAY)[0];self.assertTrue(r['eligible']);self.assertEqual((r['price'],r['shipping'],r['format']),('69.99','10.00','fixed'));self.assertFalse(r['verified'])
    def test_other_format(self):
        r=c.preview(sample(price='1.234,56 €',ship='Versand: 12,00 €'),DAY)[0];self.assertEqual((r['price'],r['shipping']),('1234.56','12.00'))
    def test_free(self):self.assertEqual(c.preview(sample(ship='Kostenloser Versand'),DAY)[0]['shipping'],'0.00')
    def test_unknown_shipping(self):
        r=c.preview(sample(ship='Abholung möglich'),DAY)[0];self.assertTrue(r['eligible']);self.assertIsNone(r['shipping']);self.assertIsNone(f.screen(c.selected_tsv(sample(ship='Abholung möglich'),DAY,[r['id']],True),DAY,'2',50,7)[0]['unit_hint'])
    def test_auction(self):
        r=c.preview(sample(kind='5 Gebote'),DAY)[0];self.assertEqual(r['format'],'auction');self.assertTrue(r['eligible']);self.assertIsNone(f.screen(c.selected_tsv(sample(kind='5 Gebote'),DAY,[r['id']],True),DAY,'2',50,7)[0]['unit_hint'])
    def test_mixed_format(self):self.assertFalse(c.preview(sample(kind='5 Gebote\nSofort-Kaufen'),DAY)[0]['eligible'])
    def test_ended(self):self.assertFalse(c.preview(sample()+'\nDieses Angebot wurde beendet.',DAY)[0]['eligible'])
    def test_range(self):self.assertFalse(c.preview(sample(price='ab EUR 69,99'),DAY)[0]['eligible'])
    def test_piece(self):self.assertFalse(c.preview(sample(title='Hot Wheels 100 Stück zur Auswahl'),DAY)[0]['eligible'])
    def test_two_prices(self):self.assertFalse(c.preview(sample()+'\nEUR 59,99',DAY)[0]['eligible'])
    def test_multiple_shipping(self):self.assertFalse(c.preview(sample()+'\nKostenloser Versand',DAY)[0]['eligible'])
    def test_unparsed_money(self):self.assertFalse(c.preview(sample()+'\nUVP EUR 99,99',DAY)[0]['eligible'])
    def test_currency(self):self.assertFalse(c.preview(sample()+'\nUSD 89.99',DAY)[0]['eligible'])
    def test_duplicate(self):self.assertTrue(all(not r['eligible'] for r in c.preview(sample()+'\n'+sample(),DAY)))
    def test_invalid_url(self):self.assertRaises(ValueError,c.preview,sample(url='https://example.com/itm/123456789012'),DAY)
    def test_no_title(self):self.assertFalse(c.preview(sample(title='Nur eine Sammlung'),DAY)[0]['eligible'])
    def test_requires_confirmation(self):self.assertRaises(ValueError,c.selected_tsv,sample(),DAY,[URL.split('/')[-1]],False)
    def test_select_blocked(self):self.assertRaises(ValueError,c.selected_tsv,sample(kind='unbekannt'),DAY,[URL.split('/')[-1]],True)
    def test_screen(self):
        text=sample()+'\n'+sample(OTHER,price='EUR 150,00');rows=c.preview(text,DAY);tsv=c.selected_tsv(text,DAY,[r['id'] for r in rows],True);rank=f.screen(tsv,DAY,'1',50,7);self.assertEqual(rank[0]['unit_hint'],'0.80');self.assertEqual(rank[1]['priority'],'check_or_skip')
    def test_ui(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Data(Path(tmp)/'db',Path(tmp)/'photos');self.addCleanup(d.close);ui=UI(d,'token');self.assertIn(b'finder-clip',ui.page('/finder'));fields={'raw':[sample()],'as_of':[DAY],'reference_on':[DAY],'max_unit':['2'],'min_qty':['50'],'max_age':['7']};path,msg,html=ui.action('finder-clip',fields,[]);self.assertEqual(path,'/finder');self.assertIn('finder-clip-screen',html);fields.update(selected=[URL.split('/')[-1]],confirmed=['yes']);path,msg,html=ui.action('finder-clip-screen',fields,[]);self.assertIn('0.80',html);self.assertFalse(d.opportunities.all())
    def test_age(self):
        raw=c.selected_tsv(sample(),DAY,[URL.split('/')[-1]],True)
        self.assertIn('Stara obserwacja',f.screen(raw,'2026-12-20','2',50,7)[0]['reasons'])
        self.assertRaises(ValueError,f.screen,raw,'2026-12-07','2',50,7)
