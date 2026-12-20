import unittest,tempfile
from pathlib import Path
from app.product_research_clip import parse
from app.ui import Data,UI
# Table fields transcribed from two user-supplied clipboard samples, account header omitted.
LAND=[
('*Hot Wheels Toyota Land Cruiser 80 (4)*','3,53','Auktion','0,32','0', '3','30. Nov. 2026'),
('Hot Wheels Hot Trucks 2021 Toyota Land Cruiser 80 grau GRX22 1/64','4,13','Festpreis','4,33','0','–','23. Okt. 2026'),
('*Hot Wheels Toyota Land Cruiser 80 (22397)*','3,68','Auktion','0,83','0','4','27. Sept. 2026'),
('*Hot Wheels Real Riders Umbau Toyota Land Cruiser 80 (22)*','3,56','Auktion','0,11','0','3','16. Nov. 2026'),
('*Hot Wheels Real Riders Umbau Toyota Land Cruiser 80 (23)*','1,78','Auktion','0,17','0','2','16. Nov. 2026'),
('*Hot Wheels Toyota Land Cruiser 80 (1158)*','5,06','Auktion','0,31','0','5','21. Nov. 2026'),
('Hot Wheels Toyota Land Cruiser 80 4/5 Set 1:64 Modellauto Kinder Spielzeug 4x4','9,26','Festpreis','5,12','0','–','20. Okt. 2026'),
('Hot Wheels - Toyota Land Cruiser HDJ 80 Series - Toyota Series 2025 - JCB74','9,89','Festpreis','3,33','0','–','28. Nov. 2026'),
('Hot Wheels Toyota Land Cruiser 80 Silver Series Toyota Trucks 3/5 JDY86','5,14','Festpreis','2,98','0','–','8. Nov. 2026'),
('Toyota Land Cruiser 80  Grey 7/10  *** Hot Wheels Trucks 1:64','4,92','Festpreis','4,92','0','–','1. Dez. 2026'),
('Toyota Land Cruiser 80  *** Hot Wheels Mud Studs 2/5  1:64','3,95','Festpreis','0,00','100','–','23. Nov. 2026')]
CHEVY=[("Hot Wheels '55 Chevy Bel Air Gasser Blau HW Workshop 2014 OVP",'4,19','Festpreis','0,43','0','–','14. Okt. 2026'),("Hot Wheels HW Workshop 2014 '55 Chevy Bel Air Gasser Chevrolet 1:64 Blau OVP",'4,15','Festpreis','0,97','0','–','18. Okt. 2026')]
def sample(rows=LAND,filters=True):
    out=['Produkte recherchieren','ebay.de']
    if filters:out+=['Land des Käufers - Deutschland','Land des Verkäufers - Deutschland']
    out+=['VerkauftAktiv','Angebot','Aktionen','Durchschn. Verkaufspreis','Durchschn. Versandkosten','Insgesamt verkauft','Umsatz mit Artikeln','Gebote','Letzter Verkauf am']
    for t,p,f,s,free,b,d in rows:out += [t,', Vorschau des Bildes anzeigen',' '.join(t.split()),'Bearbeiten',p+' €',f,s+' €',free+'% Kostenloser Versand','1',p+' €',b,d]
    return '\n'.join(out+['Seite 1','Ergebnisse pro Seite','50'])
class ResearchClip(unittest.TestCase):
    def test_land(self):
        r=parse(sample(), 'GRX22');self.assertEqual(len(r['rows']),11);self.assertEqual(r['quantity'],11);self.assertEqual(r['page_average'],'4.99');self.assertEqual(r['buyer'],'Deutschland');self.assertEqual(r['seller'],'Deutschland');self.assertFalse(r['verified']);self.assertEqual(r['rows'][1]['price'],'4.13');self.assertIn('Kod zgodny',r['rows'][1]['assessment']);self.assertEqual(r['rows'][0]['format'],'Auktion');self.assertEqual(r['rows'][10]['shipping'],'0.00')
    def test_chevy(self):
        r=parse(sample(CHEVY,False));self.assertEqual(r['page_average'],'4.17');self.assertEqual(r['buyer'],'Niepotwierdzony');self.assertEqual(r['seller'],'Niepotwierdzony')
    def test_flags(self):
        r=parse(sample());self.assertEqual(sum('Przeróbka' in x['assessment'] for x in r['rows']),2);self.assertEqual(sum('Możliwy zestaw' in x['assessment'] for x in r['rows']),1)
    def test_duplicate(self):self.assertTrue(parse(sample([LAND[0]]*2))['rows'][1]['possible_duplicate'])
    def test_invalid(self):
        for s in [sample().replace('Seite 1',''),sample().replace('3,53 €','oops',1),sample().replace('Letzter Verkauf am','Other'),sample().replace('30. Nov. 2026','31. Nov. 2026')]:
            with self.assertRaises(ValueError):parse(s)
    def test_ui_read_only(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);d=Data(p/'db',p/'photos')
            try:
                ui=UI(d,'x');self.assertIn('Produktrecherche: wklej stronę eBay',ui.page('/market-research').decode());path,msg,html=ui.action('product-research-clip',{'research_text':[sample()],'code':['GRX22']},[]);self.assertEqual(path,'/market-research');self.assertIn('4.99',html);self.assertIn('GRX22',html);self.assertFalse(d.comps.all())
            finally:d.close()
