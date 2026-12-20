import copy,json,subprocess,sys,unittest
from pathlib import Path
from jarvis_hw import valuation_snapshot_v160 as snap,historical_valuation_v161 as hist,valuation_bundle_v162 as bundle,valuation_panel_v163 as panel
from jarvis_hw import capture_review_v155 as review,capture_approval_v151 as approvals,historical_operator_v164 as operator
from test_v150_154 import Setup,ID
from test_v145_149 import NOW,T1
from test_v155_159 import envelope,decision,sale,DAY
from test_v61 import lot,COST,S

class HistoricalSetup(Setup):
    def prepare(self):
        sel=self.init();self.lot=lot();self.lot['declared_quantity']=25
        self.ap=review.reviewed_selection(self.cfg,self.dir,sel,25,NOW,confirmed=True)
        self.cost={k:v for k,v in COST.items() if k not in ('purchase','inbound')}
    def freeze(self):
        self.prepare();return snap.freeze(self.cfg,self.dir,self.ap,self.lot,NOW,lot_confirmed=True)
    def sales(self):
        p=envelope(self.lot,[sale(i) for i in range(1,4)])
        return [decision(self.lot,p,['S0001','S0002','S0003'])]
    def pack(self,s,inputs=None,**kw):
        args=dict(snapshot=s,inputs=[] if inputs is None else inputs,as_of=DAY,costs=self.cost,scenarios=[S]);args.update(kw);return bundle.build(**args)

class V160(HistoricalSetup):
    def test_roundtrip(self):
        s=self.freeze();self.assertEqual(snap.verify(s),s);self.assertEqual(s['link']['bid_cents'],4000);self.assertFalse(s['live_actions'])
    def test_not_confirmed(self):
        self.prepare();self.assertRaises(ValueError,snap.freeze,self.cfg,self.dir,self.ap,self.lot,NOW)
    def test_stale(self):
        self.prepare();self.assertRaises(ValueError,snap.freeze,self.cfg,self.dir,self.ap,self.lot,'2026-12-11T09:05:00+01:00',lot_confirmed=True)
    def test_superseded(self):
        self.prepare();self.tick(T1);self.assertRaises(ValueError,snap.freeze,self.cfg,self.dir,self.ap,self.lot,T1,lot_confirmed=True)
    def test_quantity(self):
        self.prepare();self.lot['declared_quantity']=26;self.assertRaises(ValueError,snap.freeze,self.cfg,self.dir,self.ap,self.lot,NOW,lot_confirmed=True)
    def test_tamper(self):
        s=self.freeze();s['link']['bid_cents']=0;self.assertRaises(ValueError,snap.verify,s)
    def test_detached_copy(self):
        s=self.freeze();self.lot['declared_quantity']=99;self.cfg['query']='different';self.assertEqual(snap.verify(s)['lot']['declared_quantity'],25)
    def test_alarm_permit_refused(self):
        self.prepare();ap=approvals.prepare(self.cfg,self.dir,self.ap['selection'],25,NOW,confirmed=True);self.assertRaises(ValueError,snap.freeze,self.cfg,self.dir,ap,self.lot,NOW,lot_confirmed=True)

class V161(HistoricalSetup):
    def test_later_offline(self):
        s=self.freeze();self.tick(T1);r=hist.evaluate(s,self.sales(),'2026-12-15',self.cost,[S]);self.assertEqual(r['coverage']['priced'],2);self.assertEqual(r['historical_bid_cents'],4000);self.assertFalse(r['live_price_known']);self.assertFalse(r['bid'])
    def test_no_prices(self):
        s=self.freeze();r=hist.evaluate(s,[],DAY,self.cost,[S]);self.assertEqual(r['coverage']['unpriced'],25);self.assertIsNone(r['scenarios'][0]['forecast']);self.assertIsNone(r['scenarios'][0]['hypothetical_historical_ceiling_eur'])
    def test_earlier_date(self):
        s=self.freeze();self.assertRaises(ValueError,hist.evaluate,s,[],'2026-12-10',self.cost,[S])
    def test_cannot_override_bid(self):
        s=self.freeze();self.assertRaises(ValueError,hist.evaluate,s,[],DAY,dict(self.cost,purchase='0'),[S])
    def test_stale_sales(self):
        s=self.freeze();r=hist.evaluate(s,self.sales(),'2027-01-15',self.cost,[S],max_age=7);self.assertEqual(r['coverage']['priced'],0)
    def test_costs_match(self):
        s=self.freeze();r=hist.evaluate(s,self.sales(),DAY,self.cost,[S]);self.assertEqual(r['costs']['purchase'],'40');self.assertEqual(r['costs']['inbound'],'5');self.assertEqual(r['coverage'],r['research']['coverage'])

class V162(HistoricalSetup):
    def test_replay(self):
        s=self.freeze();b=self.pack(s,self.sales());self.assertEqual(bundle.verify(b),b['result'])
    def test_tamper(self):
        s=self.freeze();b=self.pack(s);b['result']['live_price_known']=True;self.assertRaises(ValueError,bundle.verify,b)
    def test_changed_hash(self):
        s=self.freeze();b=self.pack(s);b['sha256']='a'*64;self.assertRaises(ValueError,bundle.verify,b)
    def test_comparison(self):
        s=self.freeze();i=self.sales();a=self.pack(s,i);b=self.pack(s,i,costs=dict(self.cost,packing_per_order='2'));c=bundle.compare(a,b);self.assertEqual(c['rows'][0]['hypothetical_ceiling_delta_eur'],'-2.00');self.assertFalse(c['live_actions'])
    def test_no_samples_comparison(self):
        s=self.freeze();a=self.pack(s);self.assertIsNone(bundle.compare(a,a)['rows'][0]['hypothetical_ceiling_delta_eur'])
    def test_date_mismatch(self):
        s=self.freeze();a=self.pack(s);b=self.pack(s,as_of='2026-12-12');self.assertRaises(ValueError,bundle.compare,a,b)
    def test_evidence_mismatch(self):
        s=self.freeze();a=self.pack(s);b=self.pack(s,self.sales());self.assertRaises(ValueError,bundle.compare,a,b)
    def test_scenario_names(self):
        s=self.freeze();a=self.pack(s);b=self.pack(s,scenarios=[dict(S,name='new')]);self.assertRaises(ValueError,bundle.compare,a,b)

class V163(HistoricalSetup):
    def test_html_labels(self):
        s=self.freeze();h=panel.render(self.pack(s));self.assertIn('DANE TESTOWE',h);self.assertIn('Brak bieżącej ceny',h);self.assertIn('Brak danych',h);self.assertIn('25',h)
    def test_no_scripts_or_remote(self):
        s=self.freeze();h=panel.render(self.pack(s,scenarios=[dict(S,name='<script>alert(1)</script>')]));self.assertNotIn('<script>',h);self.assertIn('&lt;script&gt;',h);self.assertNotIn('https://',h);self.assertIn("default-src 'none'",h)
    def test_reject_bad_bundle(self):
        s=self.freeze();b=self.pack(s);b['result']['mode']='authorized_read';self.assertRaises(ValueError,panel.render,b)
    def test_cost_labels(self):
        s=self.freeze();h=panel.render(self.pack(s,self.sales()));self.assertIn('Założenia kosztowe',h);self.assertIn('Prognozowany zysk przed podatkiem',h);self.assertNotIn('profit_before_tax_eur',h)
    def test_median(self):
        s=self.freeze();h=panel.render(self.pack(s,self.sales()));self.assertIn('10.00 €',h);self.assertIn('40,00 €',h);self.assertIn('5,00 €',h)

class V164(HistoricalSetup):
    def write(self,name,data):
        p=self.dir/name;p.write_text(json.dumps(data));return p
    def run_cli(self,*a):
        return subprocess.run([sys.executable,'-B','-m','jarvis_hw.historical_operator_v164',*map(str,a)],capture_output=True,text=True)
    def test_cli_pipeline(self):
        s=self.freeze();ss=self.write('snapshot.json',s);d=self.write('decision.json',self.sales()[0]);c=self.write('costs.json',self.cost);sc=self.write('scenarios.json',[S]);b=self.dir/'bundle.json';h=self.dir/'report.html';cmp=self.dir/'compare.json'
        # Fixture dates can be ahead of system UTC; invoke analyze with injected clock for deterministic test.
        from unittest.mock import patch
        with patch.object(operator,'now',return_value='2026-12-11T12:00:00Z'):
            self.assertEqual(operator.main(['analyze','--snapshot',str(ss),'--decision',str(d),'--as-of',DAY,'--costs',str(c),'--scenarios',str(sc),'--out',str(b)]),0)
        self.assertEqual(self.run_cli('verify','--bundle',b).returncode,0);self.assertEqual(self.run_cli('html','--bundle',b,'--out',h).returncode,0);self.assertEqual(h.stat().st_mode&0o777,0o600);self.assertEqual(self.run_cli('compare','--bundle',b,'--other',b,'--out',cmp).returncode,0)
        old=h.read_bytes();self.assertNotEqual(self.run_cli('html','--bundle',b,'--out',h).returncode,0);self.assertEqual(h.read_bytes(),old)
    def test_freeze_cli(self):
        self.prepare();c=self.write('config.json',self.cfg);c.chmod(0o600);a=self.write('review.json',self.ap);l=self.write('lot.json',self.lot);out=self.dir/'snapshot.json'
        from unittest.mock import patch
        args=['freeze','--config',str(c),'--state-dir',str(self.dir),'--review',str(a),'--lot',str(l),'--out',str(out)]
        with patch.object(operator,'now',return_value=NOW):
            self.assertEqual(operator.main(args),1);self.assertFalse(out.exists());self.assertEqual(operator.main(args+['--lot-confirmed']),0)
        self.assertTrue(snap.verify(json.loads(out.read_text()))['historical_only'])
    def test_no_overwrite_json(self):
        s=self.freeze();b=self.write('bundle.json',self.pack(s));self.assertNotEqual(self.run_cli('compare','--bundle',b,'--other',b,'--out',b).returncode,0)
    def test_invalid_cli(self):
        b=self.write('bad.json',{});self.assertNotEqual(self.run_cli('verify','--bundle',b).returncode,0)
    def test_no_public_output(self):
        s=self.freeze();b=self.write('bundle.json',self.pack(s));p=self.dir/'public';p.mkdir(mode=0o755);self.assertNotEqual(self.run_cli('html','--bundle',b,'--out',p/'r.html').returncode,0)
