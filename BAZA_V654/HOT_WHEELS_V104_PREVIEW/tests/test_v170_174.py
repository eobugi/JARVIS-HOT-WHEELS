import csv,json,sys,subprocess,copy
from pathlib import Path
from test_v165_169 import Base
from test_v145_149 import NOW
from jarvis_hw import analysis_store_v165 as store, catalog_search_v170 as search, catalog_export_v171 as export, catalog_inventory_v172 as inv, catalog_panel_v173 as panel

class Sample(Base):
    def sample(self):
        p=self.repo();s=self.freeze();b=self.pack(s,self.sales());keys=store.register(p,b);return p,s,b,keys

class V170(Sample):
    def test_title_casefold(self):
        p,s,b,k=self.sample();r=search.search(p,query='HOT wheels');self.assertEqual(r['matched'],1);self.assertEqual(r['rows'][0]['total_cents'],4500)
    def test_quantity_cost_filters(self):
        p,*_=self.sample();self.assertEqual(search.search(p,min_quantity=26)['matched'],0);self.assertEqual(search.search(p,max_total_cents=4499)['matched'],0);self.assertEqual(search.search(p,min_quantity=25,max_total_cents=4500)['matched'],1)
    def test_mode_filter(self):
        p,*_=self.sample();self.assertEqual(search.search(p,mode='authorized_read')['matched'],0);self.assertEqual(search.search(p,mode='fixture')['matched'],1)
    def test_coverage_not_sum(self):
        p,s,b,k=self.sample();store.register(p,self.pack(s,self.sales(),as_of='2026-12-15'));r=search.search(p,coverage='partial');self.assertEqual(r['rows'][0]['best_priced'],2);self.assertEqual(search.search(p,coverage='complete')['matched'],0)
    def test_date_boundaries(self):
        p,*_=self.sample();self.assertEqual(search.search(p,since=NOW)['matched'],1);self.assertEqual(search.search(p,until=NOW)['matched'],0)
    def test_error_not_hidden_by_filter(self):
        p,*_=self.sample();(p/'junk').write_text('x');r=search.search(p,query='notfound');self.assertFalse(r['ok']);self.assertEqual(r['matched'],0);self.assertEqual(len(r['errors']),1)
    def test_invalid_filters(self):
        p=self.repo()
        for kw in [dict(min_quantity=True),dict(max_total_cents=-1),dict(since=NOW,until=NOW),dict(query='\n'),dict(coverage='unknown'),dict(order='bad')]:
            with self.subTest(kw=kw):self.assertRaises(ValueError,search.search,p,**kw)

class V171(Sample):
    def test_csv_contents(self):
        p,*_=self.sample();out=self.dir/'summary.csv';r=export.export(p,out,consent=True);self.assertEqual(r['exported'],1)
        with out.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f,delimiter=';'))
        self.assertEqual(rows[0]['tryb'],'fixture');self.assertEqual(rows[0]['suma_cent'],'4500');self.assertEqual(rows[0]['najwiecej_wycenionych'],'2')
    def test_no_consent(self):
        p=self.repo();out=self.dir/'summary.csv';self.assertRaises(ValueError,export.export,p,out);self.assertFalse(out.exists())
    def test_no_overwrite(self):
        p=self.repo();out=self.dir/'summary.csv';out.write_text('keep');self.assertRaises(FileExistsError,export.export,p,out,consent=True);self.assertEqual(out.read_text(),'keep')
    def test_formula_guard(self):
        for x in ('=1+1','  +1','\t@SUM(1)','-cmd','\n=1'):
            self.assertTrue(export.safe_text(x).startswith("'"))
        self.assertEqual(export.safe_text('Hot Wheels; "Golf"'),'Hot Wheels; "Golf"')
    def test_integrity_block(self):
        p=self.repo();(p/'junk').write_text('x');out=self.dir/'summary.csv';self.assertRaises(ValueError,export.export,p,out,consent=True);self.assertFalse(out.exists())
    def test_no_inside(self):
        p=self.repo();self.assertRaises(ValueError,export.export,p,p/'export.csv',consent=True)

class V172(Sample):
    def test_exact(self):
        p,*_=self.sample();ref=inv.inventory(p);self.assertTrue(inv.audit(p,ref)['exact'])
    def test_entire_group_deletion(self):
        p,s,b,k=self.sample();ref=inv.inventory(p)
        for f in p.iterdir():f.unlink()
        r=inv.audit(p,ref);self.assertFalse(r['ok']);self.assertEqual(r['missing_snapshots'],[k['snapshot']]);self.assertEqual(r['missing_bundles'],[k['bundle']])
    def test_addition(self):
        p,s,b,k=self.sample();ref=inv.inventory(p);new=store.register(p,self.pack(s));r=inv.audit(p,ref);self.assertTrue(r['ok']);self.assertFalse(r['exact']);self.assertEqual(r['added_bundles'],[new['bundle']])
    def test_tamper(self):
        p,*_=self.sample();ref=inv.inventory(p);ref['bundles']=[];self.assertRaises(ValueError,inv.audit,p,ref)
    def test_seal_external_approval(self):
        p=self.repo();out=self.dir/'inventory.json';self.assertRaises(ValueError,inv.seal,p,out);self.assertRaises(ValueError,inv.seal,p,p/'x.json',approved=True);inv.seal(p,out,approved=True);self.assertTrue(inv.audit(p,json.loads(out.read_text()))['exact']);self.assertRaises(FileExistsError,inv.seal,p,out,approved=True)
    def test_orphan_block(self):
        p,s,b,k=self.sample();(p/f'snapshot_{k["snapshot"]}.json').unlink();self.assertRaises(ValueError,inv.inventory,p)

class V173(Sample):
    def test_report_labels(self):
        p,*_=self.sample();h=panel.render(p);self.assertIn('DANE TESTOWE',h);self.assertIn('45,00 €',h);self.assertIn('2/25',h);self.assertIn("default-src 'none'",h);self.assertNotIn('<script',h)
    def test_empty_filter_warning(self):
        p,*_=self.sample();(p/'<script>.json').write_text('bad');h=panel.render(p,query='notfound');self.assertIn('niepełny katalog',h);self.assertIn('&lt;script&gt;',h);self.assertIn('Brak pasujących',h)
    def test_empty(self):self.assertIn('Pasujące zapisy: 0 z 0',panel.render(self.repo()))

class V174(Sample):
    def call(self,p,*args):return subprocess.run([sys.executable,'-B','-m','jarvis_hw.catalog_desk_v174','--repo',str(p),*map(str,args)],capture_output=True,text=True,timeout=15)
    def test_cli_pipeline(self):
        p,*_=self.sample();r=self.call(p,'search','--coverage','partial');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['matched'],1)
        self.assertEqual(self.call(p,'csv','--out',self.dir/'x.csv','--approve-export').returncode,0);self.assertEqual(self.call(p,'html','--out',self.dir/'x.html').returncode,0);self.assertEqual(self.call(p,'seal','--out',self.dir/'ref.json','--approve').returncode,0);self.assertEqual(self.call(p,'audit','--reference',self.dir/'ref.json').returncode,0)
    def test_cli_missing(self):
        p,*_=self.sample();ref=self.dir/'ref.json';inv.seal(p,ref,approved=True)
        for f in p.iterdir():f.unlink()
        self.assertEqual(self.call(p,'audit','--reference',ref).returncode,2)
    def test_cli_blocked(self):
        p=self.repo();self.assertEqual(self.call(p,'html','--out',p/'x.html').returncode,1);self.assertEqual(self.call(p,'csv','--out',self.dir/'x.csv').returncode,1);(p/'junk').write_text('x');self.assertEqual(self.call(p,'search').returncode,2)
