import copy,json,tempfile,unittest,subprocess,sys
from pathlib import Path
from test_v130_134 import sample
from test_v61 import lot,row,csv_rows
import test_v320_324 as s
import test_v325_329 as c
from test_v330_334 import POL
from jarvis_hw import business_flow_v344 as f
from jarvis_hw.workflow import digest

class Base(unittest.TestCase):
    def setUp(self):
        raw,self.cap,rev,self.now=sample();a=json.loads(raw)['itemSummaries'][0]
        items=[];self.entries={};self.ids=[]
        for n,title,q in [(0,'Hot Wheels Toyota Supra',1),(1,'Hot Wheels Sammlung',3),(2,'Hot Wheels Konvolut',None)]:
            id=str(123456789012+n);self.ids.append(id);x=copy.deepcopy(a);x.update(itemId='v1|'+id+'|0',title=title,currentBidPrice={'value':'4','currency':'EUR'},shippingOptions=[{'shippingCost':{'value':'1','currency':'EUR'}}]);items.append(x)
            if q is None:continue
            ll=lot();ll['declared_quantity']=q
            if q==1:ll['rows']=ll['rows'][:1]
            self.entries[id]=dict(review=dict(rev,listing_id=id,title=title,quantity=q,bid_cents=400,shipping_cents=100),lot=ll,lot_confirmed=True,sales_csv=csv_rows([row(i,item_eur='20',sold_date='2026-12-10') for i in (1,2,3)]),sales_reviewed=True)
        self.raw=json.dumps({'itemSummaries':items}).encode()
        for e in self.entries.values():e['review']['raw_sha256']=digest(self.raw)
    def run_flow(self):return f.run(self.raw,self.cap,self.now,'synthetic_fixture',self.entries,s.P,c.P,s.C,POL)
    def prepare(self):return f.prepare(self.raw,f.intake(self.raw,self.cap,self.now,'synthetic_fixture')[0],self.entries,self.now)

class V340(Base):
    def test_raw(self):
        snap,meta=f.intake(self.raw,self.cap,self.now,'synthetic_fixture');self.assertEqual(meta['parsed_count'],3);self.assertEqual(meta['raw_sha256'],digest(self.raw));self.assertTrue(all(x['status']=='unknown' for x in snap['rows']))
    def test_stale(self):self.assertRaises(ValueError,f.intake,self.raw,self.cap,'2026-12-11T09:05:00+01:00','synthetic_fixture')
    def test_duplicate(self):self.assertRaises(ValueError,f.intake,b'{"itemSummaries":[],"itemSummaries":[]}',self.cap,self.now,'synthetic_fixture')
    def test_page(self):
        x=json.loads(self.raw);x['next']='https://api.ebay.com/buy/browse/v1/item_summary/search?offset=3';x.update(total=4,limit=3,offset=0);_,m=f.intake(json.dumps(x).encode(),self.cap,self.now,'authorized_export');self.assertTrue(m['has_next']);self.assertFalse(m['source_authenticated'])
class V341(Base):
    def test_model_review_required(self):
        e=self.entries[self.ids[0]];e.update(lot=None,lot_confirmed=False,sales_csv=None,sales_reviewed=False);snap,b,t=self.prepare();self.assertNotIn(self.ids[0],b);self.assertEqual(snap['rows'][0]['status'],'active');self.assertIn('review_models',[x['state'] for x in t])
    def test_unbound(self):self.entries['123456789999']=self.entries[self.ids[0]];self.assertRaises(ValueError,self.prepare)
    def test_confirm_required(self):self.entries[self.ids[0]]['lot_confirmed']=False;self.assertRaises(ValueError,self.prepare)
    def test_review_changed(self):self.entries[self.ids[0]]['review']['bid_cents']=123;self.assertRaises(ValueError,self.prepare)
class V342(Base):
    def test_sales(self):
        _,b,_=self.prepare();self.assertEqual(len(b[self.ids[0]]['packets'][0]['rows']),3)
    def test_no_sales(self):
        self.entries[self.ids[0]].update(sales_csv=None,sales_reviewed=False);r=self.run_flow();self.assertEqual(r['report']['single']['ranked'],[]);self.assertIn('research_sold_prices',[x['state'] for x in r['meta']['review_tasks']])
    def test_sales_confirm(self):self.entries[self.ids[0]]['sales_reviewed']=False;self.assertRaises(ValueError,self.prepare)
    def test_sales_future(self):self.entries[self.ids[0]]['sales_csv']=csv_rows([row(sold_date='2027-01-01')]);self.assertRaises(ValueError,self.prepare)
class V343(Base):
    def test_end_to_end(self):
        r=self.run_flow();self.assertEqual(r['meta']['summary']['single'],1);self.assertEqual(r['meta']['summary']['partial'],1);self.assertEqual(r['report']['single']['ranked'][0]['valuation']['forecast']['profit_before_tax_eur'],'12.00');self.assertEqual(r['report']['collection']['ranked_partial'][0]['valuation']['forecast']['profit_before_tax_eur'],'29.00');self.assertEqual(len(r['queue']['proposed']),2);self.assertEqual(r['meta']['review_tasks'][0]['id'],self.ids[2])
    def test_no_send(self):
        r=self.run_flow();self.assertFalse(r['queue']['notifications_sent']);self.assertFalse(r['queue']['deduplication_applied']);self.assertTrue(all(i['delivery_status']=='not_sent' for i in r['queue']['proposed']));self.assertEqual(r['queue']['snapshot_sha256'],r['meta']['snapshot_sha256'])
    def test_no_mutation(self):
        prior=copy.deepcopy(self.entries);self.run_flow();self.assertEqual(prior,self.entries)
class V344(Base):
    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'result';m=f.export(self.run_flow(),out);self.assertEqual(f.verify_output(out)['files'],m);self.assertRaises(FileExistsError,f.export,self.run_flow(),out);self.assertIn('NIE WYSŁANO',(out/'panel.html').read_text());self.assertIn('Zadania do ręcznej weryfikacji',(out/'panel.html').read_text());self.assertEqual((out/'source.json').read_bytes(),self.raw)
    def test_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'result';f.export(self.run_flow(),out);(out/'run.json').write_text('{}');self.assertRaises(ValueError,f.verify_output,out)
    def test_missing_marker(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'result';f.export(self.run_flow(),out);(out/'complete.json').unlink();self.assertRaises((ValueError,FileNotFoundError),f.verify_output,out)
    def test_local_json(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.json';p.write_text(json.dumps({'a':'x'*70000}));self.assertEqual(len(f.load_local(p)['a']),70000);p.write_text('{"a":1,"a":2}');self.assertRaises(ValueError,f.load_local,p)
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'raw.json').write_bytes(self.raw);out=p/'out';args=[sys.executable,'-B','-m','jarvis_hw.business_flow_v344','run','--raw',str(p/'raw.json'),'--captured-at',self.cap,'--now',self.now,'--source','synthetic_fixture','--out',str(out)]
            for k,v in [('reviews',self.entries),('single-policy',s.P),('collection-policy',c.P),('costs',s.C),('alarm-policy',POL)]:
                file=p/(k+'.json');file.write_text(json.dumps(v));args+=['--'+k,str(file)]
            x=subprocess.run(args,capture_output=True);self.assertEqual(x.returncode,0,x.stderr);self.assertEqual(f.verify_output(out)['schema'],'jarvis-flow-complete-v344')
