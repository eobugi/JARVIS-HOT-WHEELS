import json,tempfile,unittest,csv,io,sys,threading,re
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from app import market_match as m,vision_local as v,research_desk as desk,research_workbench as w
from app.catalog import Car
from app.ui import Data,UI,LocalServer
ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
DAY='2026-12-07'
TITLE="Hot Wheels Custom '01 Acura Integra GSR weiß KW HW Speed Graphics 9/10 FYD03 OVP"
class Research(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name);self.d=Data(root/'db',root/'photos');self.addCleanup(self.d.close)
  self.car=Car('A','Acura',"Custom '01 Acura Integra GSR",'Hot Wheels','HW Speed Graphics','2019','FYD03','9/10 KW','white','sealed','new',(),'test','confirmed');self.d.catalog.add_many([self.car]);self.refs=json.loads((ROOT/'observations.json').read_text());self.files=[(r['file'],(ROOT/r['file']).read_bytes()) for r in self.refs]
 def batch(self,**changes):
  row=dict(sku='A',url='https://www.ebay.de/itm/266591231438?_skw=test&tracking=x',title=TITLE,kind='active',price='5,50',shipping='2,50',date=DAY,evidence='manual_listing',note='SYNTHETIC TEST only');row.update(changes);out=io.StringIO();writer=csv.DictWriter(out,fieldnames=m.HEADER,delimiter=';');writer.writeheader();writer.writerow(row);return out.getvalue()
 def test_title_match(self):
  a=m.screen(self.car,TITLE);self.assertEqual(a['status'],'candidate');self.assertFalse(a['automatic_approval'])
 def test_wrong_code(self):self.assertEqual(m.screen(self.car,TITLE.replace('FYD03','FYF02'))['status'],'reject')
 def test_wrong_model_with_code(self):self.assertEqual(m.screen(self.car,'Hot Wheels Ford Escort RS1600 FYD03 OVP')['status'],'reject')
 def test_wrong_color(self):self.assertEqual(m.screen(self.car,TITLE.replace('weiß','schwarz'))['status'],'reject')
 def test_mixed_colors(self):self.assertEqual(m.screen(self.car,TITLE+' schwarz')['status'],'review')
 def test_collection_and_mod(self):
  for x in ('zur Auswahl','2x','Konvolut','wheel swap','Prototyp','STH','Premium','lose'):
   self.assertEqual(m.screen(self.car,TITLE+' '+x)['status'],'reject',x)
 def test_wrong_ordinal(self):self.assertEqual(m.screen(self.car,TITLE.replace('9/10','3/10'))['status'],'reject')
 def test_name_only(self):self.assertEqual(m.screen(self.car,'Hot Wheels Acura Integra GSR')['status'],'review')
 def test_real_source_case(self):
  # Actual search result title from eBay index, not a confirmed observation.
  mazda=Car('M','Mazda',"'91 Mazda MX-5 Miata",'Hot Wheels','HW Speed Graphics','2019','FYB66','4/10 RYU','blue','','',(),'photo','tentative')
  self.assertEqual(m.screen(mazda,'Hot Wheels Super Treasure Hunt Ford Escort RS1600 Neu Protektor FYB66')['status'],'reject')
  self.assertEqual(m.screen(mazda,"Hot Wheels 1:64 '91 Mazda MX-5 Miata HW Speed Graphics 2019 Blau FYB66 OVP")['status'],'candidate')
 def test_acura_query_after_import(self):
  cars=w.import_observations(self.d.catalog,self.d.photos,json.dumps(self.refs),self.files,True);r=desk.desk(self.d.catalog,self.d.comps,cars[1].sku,DAY);self.assertEqual(r['strategies'][0]['query'],'Hot Wheels Acura Integra GSR KW');self.assertIsNone(r['summary']);self.assertFalse(r['price_ready'])
 def test_ocr_protocol_ten(self):
  # Human-transcribed visible text, NOT OCR results. Test only matching logic.
  rows=[]
  for r in self.refs:
   text=' '.join((r['casting'],r['series'],r['series_no'],r['markings']));rows.append(dict(file=r['file'],lines=[dict(text=text,confidence=0.9)]))
  out=v.suggest(w.manifest(self.files),rows);self.assertEqual(len(out),10);self.assertEqual([x['observation']['casting'] for x in out],[x['casting'] for x in self.refs]);self.assertEqual(out[1]['observation']['code_candidate'],'FYD03');self.assertEqual(out[9]['observation']['color'],'white')
 def test_ocr_unknown_and_ambiguous(self):
  base=w.manifest(self.files[:1]);name=base[0]['file']
  for txt in ("Mazda MX-5 Miata",'random product','FYB66',"Mazda MX-5 Miata HW J-Imports HW Speed Graphics"):
   self.assertEqual(v.suggest(base,[dict(file=name,lines=[dict(text=txt,confidence=0.9)])])[0]['observation']['casting'],'')
 def test_ocr_low_confidence(self):
  base=w.manifest(self.files[:1]);self.assertEqual(v.suggest(base,[dict(file=base[0]['file'],lines=[dict(text='Mazda MX-5 Miata HW Speed Graphics',confidence=0.1)])])[0]['observation']['casting'],'')
 def test_ocr_failure(self):
  base=w.manifest(self.files[:1]);out=v.suggest(base,[dict(file=base[0]['file'],lines=[],error='failed')]);self.assertEqual(out[0]['observation']['casting'],'');self.assertEqual(out[0]['reason'],'Błąd odczytu pliku')
 def test_ocr_bad_binding(self):self.assertRaises(ValueError,v.suggest,w.manifest(self.files[:1]),[dict(file='other',lines=[])])
 @unittest.skipIf(sys.platform=='darwin','Linux-only guard check')
 def test_native_unavailable(self):self.assertRaisesRegex(ValueError,'macOS',v.native,self.files[:1])
 def test_batch_preview_no_mutation(self):
  out=m.batch_preview(self.d.catalog,self.batch(),DAY);self.assertTrue(out[0]['eligible']);self.assertEqual(out[0]['row']['price'],'5.50');self.assertEqual(out[0]['row']['url'],'https://www.ebay.de/itm/266591231438');self.assertEqual(self.d.comps.all(),[])
 def test_unavailable_is_not_zero(self):
  out=m.batch_preview(self.d.catalog,self.batch(kind='unavailable',price='',shipping=''),DAY);self.assertFalse(out[0]['eligible']);self.assertEqual(out[0]['row']['price'],'')
 def test_auction_not_fixed(self):self.assertFalse(m.batch_preview(self.d.catalog,self.batch(kind='auction'),DAY)[0]['eligible'])
 def test_unknown_shipping(self):self.assertFalse(m.batch_preview(self.d.catalog,self.batch(shipping=''),DAY)[0]['eligible'])
 def test_sold_proof_required(self):self.assertRaises(ValueError,m.batch_preview,self.d.catalog,self.batch(kind='sold'),DAY)
 def test_unconfirmed_not_importable(self):
  c=w.import_observations(self.d.catalog,self.d.photos,json.dumps(self.refs),self.files,True)[1];self.assertFalse(m.batch_preview(self.d.catalog,self.batch(sku=c.sku),DAY)[0]['eligible'])
 def test_explicit_approval_and_duplicates(self):
  self.assertRaises(ValueError,m.approved_import,self.d.comps,self.batch(),DAY,False);self.assertEqual(m.approved_import(self.d.comps,self.batch(),DAY,True),1);self.assertEqual(len(self.d.comps.all()),1);self.assertRaises(ValueError,m.approved_import,self.d.comps,self.batch(),DAY,True)
 def test_reject_price_not_saved(self):self.assertRaises(ValueError,m.approved_import,self.d.comps,self.batch(title='Ford FYD03'),DAY,True);self.assertEqual(self.d.comps.all(),[])
 def test_variant_url_and_future(self):
  for change in (dict(url='https://www.ebay.de/itm/266591231438?var=2'),dict(date='2026-12-08'),dict(url='https://ebay.de.evil.test/itm/266591231438')):self.assertRaises(ValueError,m.batch_preview,self.d.catalog,self.batch(**change),DAY)
 def test_ui_research(self):
  ui=UI(self.d,'token');html=ui.page('/market-research',{'sku':'A'}).decode();self.assertIn('Hot Wheels Acura Integra GSR KW',html);self.assertIn('Zbiorczy import',html)
  path,msg,html=ui.action('work-evidence-preview',{'as_of':[DAY],'evidence_csv':[self.batch()]},[]);self.assertIn('Zapis po ręcznym sprawdzeniu',html);self.assertEqual(self.d.comps.all(),[])
 def test_http_new_actions(self):
  root=Path(self.tmp.name)
  with LocalServer(root/'db',root/'photos') as server:
   t=threading.Thread(target=server.serve_forever);t.start();o=build_opener(ProxyHandler({}))
   try:
    with o.open(server.url+'/market-research?sku=A',timeout=5) as r:token=re.search(r'name="csrf" value="([^"]+)"',r.read().decode()).group(1)
    form={'csrf':token,'as_of':DAY,'evidence_csv':self.batch()};headers={'Origin':server.url,'Sec-Fetch-Site':'same-origin'}
    with o.open(Request(server.url+'/work-evidence-preview',data=urlencode(form).encode(),headers=headers),timeout=5) as r:self.assertIn('Zapis po ręcznym sprawdzeniu',r.read().decode())
    self.assertEqual(self.d.comps.all(),[])
    with self.assertRaises(HTTPError) as err:o.open(Request(server.url+'/work-evidence-save',data=urlencode(form).encode(),headers=headers),timeout=5)
    self.assertEqual(err.exception.code,400)
    form['confirmed']='yes'
    with o.open(Request(server.url+'/work-evidence-save',data=urlencode(form).encode(),headers=headers),timeout=5) as r:self.assertIn('Zapisano 1',r.read().decode())
    self.assertEqual(len(self.d.comps.all()),1)
   finally:server.shutdown();t.join()
