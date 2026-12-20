import copy,json,os,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from test_v160_164 import HistoricalSetup
from test_v145_149 import NOW,T1
from test_v150_154 import ID
from test_v155_159 import DAY
from jarvis_hw import analysis_store_v165 as store, analysis_history_v166 as history, collection_review_v167 as review, analysis_index_panel_v168 as panel, collection_operator_v169 as cli
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest

class Base(HistoricalSetup):
    def repo(self):
        p=self.dir/'repository';p.mkdir(mode=0o700);return p

class V165(Base):
    def test_roundtrip(self):
        p=self.repo();s=self.freeze();key=store.put(p,'snapshot',s);self.assertEqual(store.load(p,'snapshot',key),s)
    def test_bundle_register(self):
        p=self.repo();s=self.freeze();b=self.pack(s,self.sales());r=store.register(p,b);self.assertEqual(store.load(p,'bundle',r['bundle']),b);self.assertEqual(store.load(p,'snapshot',r['snapshot']),s)
    def test_idempotent(self):
        p=self.repo();s=self.freeze();k=store.put(p,'snapshot',s);f=p/f'snapshot_{k}.json';before=f.stat().st_ino;self.assertEqual(store.put(p,'snapshot',s),k);self.assertEqual(f.stat().st_ino,before);self.assertEqual(len(list(p.iterdir())),1)
    def test_corruption(self):
        p=self.repo();s=self.freeze();k=store.put(p,'snapshot',s);f=p/f'snapshot_{k}.json';f.write_bytes(b'{}');self.assertRaises(ValueError,store.load,p,'snapshot',k);self.assertRaises(ValueError,store.put,p,'snapshot',s);self.assertEqual(f.read_bytes(),b'{}')
    def test_bad_bundle(self):
        p=self.repo();b=self.pack(self.freeze());b['result']['live_price_known']=True;self.assertRaises(ValueError,store.register,p,b);self.assertEqual(list(p.iterdir()),[])
    def test_symlink(self):
        p=self.repo();s=self.freeze();raw,k=store.check('snapshot',s);other=self.dir/'other';other.write_bytes(raw);(p/f'snapshot_{k}.json').symlink_to(other);self.assertRaises(OSError,store.load,p,'snapshot',k)
    def test_permissions(self):
        p=self.repo();p.chmod(0o755);self.assertRaises(ValueError,store.put,p,'snapshot',self.freeze())
    def test_path_escape(self):
        p=self.repo();self.assertRaises(ValueError,store.load,p,'snapshot','../outside')

class V166(Base):
    def test_empty(self):
        r=history.index(self.repo());self.assertTrue(r['ok']);self.assertEqual(r['groups'],[])
    def test_history(self):
        p=self.repo();s=self.freeze();store.register(p,self.pack(s));store.register(p,self.pack(s,self.sales(),as_of='2026-12-15'));r=history.index(p);self.assertTrue(r['ok']);g=r['groups'][0];self.assertEqual(g['mode'],'fixture');self.assertEqual(g['distinct_lots'],1);self.assertEqual([x['priced'] for x in g['snapshots'][0]['analyses']],[0,2])
    def test_missing_parent(self):
        p=self.repo();b=self.pack(self.freeze());store.put(p,'bundle',b);r=history.index(p);self.assertFalse(r['ok']);self.assertEqual(r['errors'][0]['reason'],'missing_snapshot');self.assertEqual(r['groups'],[])
    def test_invalid_not_silent(self):
        p=self.repo();s=self.freeze();k=store.put(p,'snapshot',s);(p/f'snapshot_{k}.json').write_text('{}');r=history.index(p);self.assertFalse(r['ok']);self.assertEqual(r['verified_snapshots'],0)
    def test_pending_reported(self):
        p=self.repo();(p/'.pending_x').write_text('unfinished');self.assertFalse(history.index(p)['ok'])
    def test_two_snapshots(self):
        p=self.repo();s=self.freeze();store.put(p,'snapshot',s);self.tick(T1)
        from jarvis_hw.capture_select_v150 import select
        from jarvis_hw.capture_review_v155 import reviewed_selection
        from jarvis_hw.valuation_snapshot_v160 import freeze
        sel,_=select(self.cfg,self.dir,ID,T1);r=reviewed_selection(self.cfg,self.dir,sel,25,T1,confirmed=True);s2=freeze(self.cfg,self.dir,r,self.lot,T1,lot_confirmed=True);store.put(p,'snapshot',s2);g=history.index(p)['groups'][0];self.assertEqual(len(g['snapshots']),2);self.assertEqual(g['distinct_lots'],1)

class V167(Base):
    def session(self,answers,clock=lambda:NOW):
        p=self.repo();self.prepare();it=iter(answers);seen=[];r=review.run(self.cfg,self.dir,p,self.lot,clock=clock,ask=lambda _:next(it),show=seen.append);return p,r,seen
    def test_save(self):
        p,r,seen=self.session([ID,'25','SPRAWDZONE','ZAPISZ']);self.assertEqual(r['state'],'saved');self.assertFalse(r['live_actions']);self.assertEqual(store.load(p,'snapshot',r['snapshot'])['lot'],self.lot)
    def test_cancel_first(self):
        p,r,_=self.session(['STOP']);self.assertEqual(r['state'],'cancelled');self.assertEqual(list(p.iterdir()),[])
    def test_cancel_final(self):
        p,r,_=self.session([ID,'25','SPRAWDZONE','STOP']);self.assertEqual(r['state'],'cancelled');self.assertEqual(list(p.iterdir()),[])
    def test_quantity_mismatch(self):
        self.assertRaises(ValueError,self.session,[ID,'24','SPRAWDZONE','ZAPISZ'])
    def test_expired_on_confirmation(self):
        p=self.repo();self.prepare();it=iter([ID,'25','SPRAWDZONE','ZAPISZ']);clock=[NOW]
        def ask(_):
            v=next(it)
            if v=='ZAPISZ':clock[0]='2026-12-11T09:05:00+01:00'
            return v
        self.assertRaises(ValueError,review.run,self.cfg,self.dir,p,self.lot,clock=lambda:clock[0],ask=ask,show=lambda _:None);self.assertEqual(list(p.iterdir()),[])

class V168(Base):
    def test_empty_html(self):self.assertIn('Brak zapisów',panel.render(self.repo()))
    def test_fixture_labels(self):
        p=self.repo();store.register(p,self.pack(self.freeze(),self.sales()));h=panel.render(p);self.assertIn('DANE TESTOWE',h);self.assertIn('wycenione 2, niewycenione 23',h);self.assertIn('Brak bieżącej ceny',h);self.assertNotIn('<script',h);self.assertIn("default-src 'none'",h)
    def test_error_warning(self):
        p=self.repo();(p/'<script>.json').write_text('bad');h=panel.render(p);self.assertIn('niepełny katalog',h);self.assertIn('&lt;script&gt;',h);self.assertNotIn('<script>',h)

class V169(Base):
    def call(self,p,*args):return subprocess.run([sys.executable,'-B','-m','jarvis_hw.collection_operator_v169','--repo',str(p),*map(str,args)],capture_output=True,text=True,timeout=10)
    def test_cli_pipeline(self):
        p=self.repo();b=self.pack(self.freeze());f=self.dir/'input.json';f.write_bytes(encoded(b));r=self.call(p,'bundle','--file',f);self.assertEqual(r.returncode,0,r.stderr);key=json.loads(r.stdout)['bundle'];self.assertEqual(self.call(p,'list').returncode,0);out=self.dir/'history.html';self.assertEqual(self.call(p,'html','--out',out).returncode,0);self.assertEqual(self.call(p,'detail','--id',key,'--out',self.dir/'detail.html').returncode,0);self.assertEqual(self.call(p,'compare','--id',key,'--other',key,'--out',self.dir/'comparison.json').returncode,0);self.assertNotEqual(self.call(p,'html','--out',out).returncode,0)
    def test_bad_repo(self):
        p=self.repo();(p/'junk').write_text('x');self.assertEqual(self.call(p,'list').returncode,2)
    def test_invalid_id(self):self.assertEqual(self.call(self.repo(),'detail','--id','../bad','--out',self.dir/'bad').returncode,1)
    def test_review_integration(self):
        p=self.repo();self.prepare();config=self.dir/'config.json';config.write_text(json.dumps(self.cfg));config.chmod(0o600);lot=self.dir/'lot.json';lot.write_text(json.dumps(self.lot));it=iter([ID,'25','SPRAWDZONE','ZAPISZ'])
        with patch.object(cli,'now',return_value=NOW),patch('builtins.input',side_effect=lambda _:next(it)):
            self.assertEqual(cli.main(['--repo',str(p),'review','--config',str(config),'--state-dir',str(self.dir),'--lot',str(lot)]),0)
        self.assertEqual(history.index(p)['verified_snapshots'],1)
