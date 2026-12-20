import copy,csv,io,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from jarvis_hw import capture_review_v155 as review,sales_provenance_v156 as prov,research_queue_v157 as research,valuation_operator_v158 as val,operator_v159 as op
from jarvis_hw import sales_intake_v62 as intake,capture_approval_v151 as approvals
from test_v150_154 import Setup,ID,LotSetup
from test_v145_149 import NOW,T1,result
from test_v61 import lot,row,COST,S,DAY

DAY='2026-12-11'
def raw(rows):
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=intake.FIELDS,delimiter=';');w.writeheader();w.writerows(rows);return f.getvalue().encode()
def sale(i=1,**kw):return dict(row(i),kind='sold',**kw) if not kw else dict(dict(row(i),kind='sold'),**kw)
def envelope(l,rows=None):return prov.prepare(l,raw(rows or [sale()]),DAY,'authorized_ebay_de_export',NOW,reviewed=True)
def decision(l,e,ids=None):
    ids=ids or ['S0001'];return dict(envelope=e,accepted=ids,confirmation='ACCEPT '+prov.approval_code(l,e,ids))
class V155(Setup):
    def run_session(self,answers,**kw):
        answers=iter(answers);self.shown=[];self.saved=[];self.calls=[];ad=self.dir/'alarm';ad.mkdir(mode=0o700,exist_ok=True)
        opts=dict(clock=lambda:NOW,ask=lambda q:next(answers),show=self.shown.append,save_approval=self.saved.append,transport=lambda *a,**k:self.calls.append(a) or {'state':'accepted','provider_id':'abc'})
        opts.update(kw);return review.session(self.cfg,self.dir,ad,**opts)
    def test_preview_fixture(self):
        self.init();self.assertEqual(self.run_session([ID,'25','SPRAWDZONE'],allow_send=True)['state'],'preview_only');self.assertEqual(len(self.saved),1);self.assertEqual(self.calls,[])
    def test_cancel(self):
        self.init();self.assertEqual(self.run_session(['STOP'])['state'],'cancelled');self.assertEqual(self.saved,[])
    def test_wrong_qty(self):
        self.init();self.assertRaises(ValueError,self.run_session,[ID,'-5'])
    def test_no_send_default(self):
        self.init('authorized_read');self.assertEqual(self.run_session([ID,'25','SPRAWDZONE'])['state'],'preview_only');self.assertEqual(self.calls,[])
    def test_send_with_code(self):
        self.init('authorized_read');answers=iter([ID,'25','SPRAWDZONE']);self.assertEqual(self.run_session([],allow_send=True,ask=lambda q: 'SEND '+self.saved[-1]['approval_code'] if q.startswith('SEND') else next(answers))['state'],'accepted');self.assertEqual(len(self.calls),1)
    def test_wrong_code(self):
        self.init('authorized_read');self.assertEqual(self.run_session([ID,'25','SPRAWDZONE','SEND wrong'],allow_send=True)['state'],'cancelled');self.assertEqual(self.calls,[])
    def test_superseded_during_review(self):
        self.init();answers=iter([ID,'25','SPRAWDZONE']);defn=lambda q: next(answers)
        def ask(q):
            x=defn(q)
            if x=='SPRAWDZONE':self.tick(T1)
            return x
        self.assertRaises(ValueError,self.run_session,[],ask=ask)
    def test_valuation_review_without_permit(self):
        self.init();self.assertEqual(self.run_session([ID,'25','SPRAWDZONE'],valuation_only=True)['state'],'preview_only');self.assertEqual(self.saved[0]['schema'],'jarvis-capture-review-v155');self.assertEqual(self.calls,[])
        self.assertEqual(review.verify_review(self.cfg,self.dir,self.saved[0],NOW)['review']['quantity'],25)
    def test_review_tampered(self):
        self.init();self.run_session([ID,'25','SPRAWDZONE'],valuation_only=True);p=self.saved[0];p['evidence']['review']['bid_cents']=0;self.assertRaises(ValueError,review.verify_review,self.cfg,self.dir,p,NOW)
class V156(unittest.TestCase):
    def test_bom_bytes(self):
        l=lot();r=b'\xef\xbb\xbf'+raw([sale()]);p=prov.prepare(l,r,DAY,'authorized_ebay_de_export',NOW,reviewed=True);self.assertEqual(prov.verify(l,p),p['stage']);self.assertFalse(p['source_authenticated'])
    def test_source_mismatch(self):
        self.assertRaises(ValueError,prov.prepare,lot(),raw([sale()]),DAY,'ebay_de_product_research',NOW,reviewed=True)
    def test_review_required(self):
        self.assertRaises(ValueError,prov.prepare,lot(),raw([sale()]),DAY,'authorized_ebay_de_export',NOW)
    def test_future(self):
        self.assertRaises(ValueError,prov.prepare,lot(),raw([sale()]),DAY,'authorized_ebay_de_export','2026-12-12T00:00:00Z',reviewed=True)
    def test_changed_bytes(self):
        l=lot();p=envelope(l);p['raw_sha256']='a'*64;self.assertRaises(ValueError,prov.verify,l,p)
    def test_unknown_price_blocked(self):
        l=lot();p=envelope(l,[sale(kind='sold_price_unknown')]);self.assertRaises(ValueError,prov.approval_code,l,p,['S0001'])
    def test_approval(self):
        l=lot();p=envelope(l);d=decision(l,p);self.assertEqual(len(prov.approved_packet(l,p,d['accepted'],d['confirmation'])['rows']),1);self.assertRaises(ValueError,prov.approved_packet,l,p,['S0001'],'ACCEPT nope')
    def test_active_blocked(self):
        l=lot();p=envelope(l,[sale(kind='active')]);self.assertRaises(ValueError,prov.approval_code,l,p,['S0001'])
class V157(unittest.TestCase):
    def test_empty(self):
        q=research.queue(lot(),[],DAY);self.assertEqual(q['coverage']['unpriced'],3);self.assertEqual(q['tasks'][0]['missing_sales'],3);self.assertEqual(q['unidentified_quantity'],1)
    def test_coverage(self):
        l=lot();e=envelope(l,[sale(i) for i in range(1,4)]);q=research.queue(l,[decision(l,e,['S0001','S0002','S0003'])],DAY);self.assertEqual(q['tasks'],[]);self.assertEqual(q['coverage']['priced'],2)
    def test_duplicate_source(self):
        l=lot();d=decision(l,envelope(l));self.assertRaises(ValueError,research.packets,l,[d,d])
    def test_cross_source_duplicate(self):
        l=lot();d=decision(l,envelope(l));e=envelope(l,[sale(review_note='another review')]);q=research.queue(l,[d,decision(l,e)],DAY);self.assertEqual(q['tasks'][0]['samples'],0)
    def test_wrong_confirmation(self):
        l=lot();d=decision(l,envelope(l));d['confirmation']='ACCEPT nope';self.assertRaises(ValueError,research.packets,l,[d])
class V158(Setup):
    def setup_report(self):
        sel=self.init();self.lot=lot();self.lot['declared_quantity']=25;self.ap=approvals.prepare(self.cfg,self.dir,sel,25,NOW,confirmed=True);self.cost={k:v for k,v in COST.items() if k not in ('purchase','inbound')}
    def calc(self,inputs,**kw):
        opts=dict(lot_confirmed=True);opts.update(kw);return val.report(self.cfg,self.dir,self.ap,self.lot,inputs,NOW,self.cost,[S],**opts)
    def test_no_prices(self):
        self.setup_report();r=self.calc([]);self.assertIsNone(r['valuation']['scenarios'][0]['forecast']);self.assertFalse(r['push']);self.assertEqual(r['mode'],'fixture')
    def test_priced(self):
        self.setup_report();e=envelope(self.lot,[sale(i) for i in range(1,4)]);r=self.calc([decision(self.lot,e,['S0001','S0002','S0003'])]);self.assertEqual(r['valuation']['coverage'],r['research']['coverage']);self.assertEqual(r['valuation']['coverage']['priced'],2);self.assertFalse(r['bid'])
    def test_manual_link(self):
        self.setup_report();self.assertRaises(ValueError,self.calc,[],lot_confirmed=False)
    def test_changed_capture(self):
        self.setup_report();self.tick(T1);self.assertRaises(ValueError,self.calc,[])
    def test_changed_cost(self):
        self.setup_report();self.cost['purchase']='0';self.assertRaises(ValueError,self.calc,[])
    def test_valuation_without_alarm_permit(self):
        self.setup_report();self.ap=review.reviewed_selection(self.cfg,self.dir,self.ap['selection'],25,NOW,confirmed=True);self.assertEqual(self.calc([])['valuation']['coverage']['priced'],0)
class V159(unittest.TestCase):
    def test_workflow(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);l=p/'lot.json';l.write_text(json.dumps(lot()));c=p/'source.csv';c.write_bytes(raw([sale()]));e=p/'envelope.json';d=p/'decision.json';q=p/'queue.json'
            def run(*args):return subprocess.run([sys.executable,'-B','-m','jarvis_hw.operator_v159',*map(str,args)],capture_output=True,text=True)
            stage=['stage','--lot',l,'--csv',c,'--source','authorized_ebay_de_export','--as-of',DAY,'--captured-at',NOW,'--out',e]
            self.assertNotEqual(run(*stage).returncode,0);self.assertEqual(run(*stage,'--reviewed-source').returncode,0);old=e.read_bytes();self.assertNotEqual(run(*stage,'--reviewed-source').returncode,0);self.assertEqual(e.read_bytes(),old)
            args=['decision','--lot',l,'--envelope',e,'--id','S0001'];r=run(*args);self.assertEqual(r.returncode,0,r.stderr);code=json.loads(r.stdout)['kod'];self.assertEqual(run(*args,'--confirmation',code,'--out',d).returncode,0)
            r=run('research','--lot',l,'--decision',d,'--as-of',DAY,'--out',q);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(q.read_text())['tasks'][0]['missing_sales'],2)
    def test_duplicate_json(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a';p.write_text('{"a":1,"a":2}');self.assertRaises(ValueError,op.read_json,p)
    def test_inputs(self):
        from argparse import Namespace
        self.assertEqual(op.inputs(Namespace(inputs=None,decision=[])),[]);self.assertRaises(ValueError,op.inputs,Namespace(inputs='a',decision=['b']))
