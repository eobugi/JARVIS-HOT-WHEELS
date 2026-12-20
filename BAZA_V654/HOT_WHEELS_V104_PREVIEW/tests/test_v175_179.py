import hashlib,json,subprocess,sys,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from jarvis_hw import desk_routes_v175 as routes,m1_preflight_v176 as pf,desk_overview_v177 as ov,desk_panel_v178 as panel,desk_v179 as cli
from test_v140_144 import Temp
from test_v170_174 import Sample
from jarvis_hw.monitor_config_v140 import create

class V175(unittest.TestCase):
    def test_priority(self):self.assertEqual(routes.ROUTES[0].key,'m1');self.assertTrue(routes.ROUTES[0].guidance_only)
    def test_choice(self):self.assertEqual(routes.choose(' 2 '),'demo');self.assertIsNone(routes.choose('0'))
    def test_reject(self):
        for x in ('push-urgent','1;ls','-1','99','',None):self.assertRaises(ValueError,routes.choose,x)
    def test_requirements(self):self.assertEqual(routes.missing('alarms',{'config':'a','state_dir':'b'}),['alarm_dir']);self.assertEqual(routes.missing('catalog',{'repo':'x'}),[])
    def test_no_live_routes(self):
        for x in ('push-normal','push-urgent','ebay-probe','receipt','tick','run'):self.assertRaises(ValueError,routes.route,x)

class V176(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        lines=[]
        for n in pf.FILES:
            p=self.root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(n);lines.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+n)
        self.man=self.root/'MANIFEST.sha256';self.man.write_text('\n'.join(lines)+'\n')
    def tearDown(self):self.tmp.cleanup()
    def test_valid(self):r=pf.preflight(self.root);self.assertTrue(r['pliki_zgodne']);self.assertEqual(r['alarm_fizyczny'],'niezweryfikowany_tym_testem');self.assertFalse(r['siec'])
    def test_tamper(self):(self.root/pf.FILES[0]).write_text('bad');self.assertFalse(pf.preflight(self.root)['pliki_zgodne'])
    def test_missing(self):(self.root/pf.FILES[0]).unlink();self.assertEqual(pf.preflight(self.root)['pliki'][0]['stan'],'brak_lub_niebezpieczny')
    def test_duplicate(self):self.man.write_text(self.man.read_text()*2);self.assertFalse(pf.preflight(self.root)['manifest_poprawny_format'])
    def test_symlink(self):p=self.root/pf.FILES[0];p.unlink();p.symlink_to(self.man);self.assertFalse(pf.preflight(self.root)['pliki_zgodne'])
    def test_plan_order(self):r=pf.acceptance_plan();self.assertEqual([x['id'] for x in r['kroki']],['isolate','demo','push-normal','push-urgent','ebay-probe','listing-v139']);self.assertFalse(r['wysylka'])

class V177(Temp):
    def test_missing_not_zero(self):r=ov.overview(cli.ROOT,{});self.assertEqual(r['alarmy'],{'stan':'nie_skonfigurowano'});self.assertEqual(r['katalog'],{'stan':'nie_skonfigurowano'})
    def test_separate_dirs(self):
        create(self.config,self.cfg,approved=True);self.attempt();self.poll();repo=self.d/'repo';repo.mkdir(mode=0o700);r=ov.overview(cli.ROOT,{'config':self.config,'alarm_dir':self.d,'state_dir':self.d/'notthere','repo':repo});self.assertEqual(r['alarmy']['proby'],1);self.assertEqual(r['alarmy']['potwierdzenia'],1);self.assertEqual(r['odczyty']['stan'],'blad_lokalnych_danych');self.assertEqual(r['katalog']['snapshoty'],0);self.assertNotIn('a'*30,json.dumps(r))
    def test_bad_catalog(self):repo=self.d/'repo';repo.mkdir(mode=0o700);(repo/'junk').touch();r=ov.overview(cli.ROOT,{'repo':repo});self.assertEqual(r['katalog']['stan'],'blad_integralnosci');self.assertEqual(r['katalog']['liczba_bledow'],1)
    def test_bad_config(self):r=ov.overview(cli.ROOT,{'config':self.config,'alarm_dir':self.d});self.assertEqual(r['alarmy']['stan'],'blad_lokalnych_danych');self.assertEqual(r['odczyty']['stan'],'nie_skonfigurowano')
    def test_capture_summary(self):
        create(self.config,self.cfg,approved=True)
        from jarvis_hw.scheduled_capture_v147 import start
        from test_v120_124 import NOW
        start(self.cfg,self.d,NOW,authorized=True);r=ov.overview(cli.ROOT,{'config':self.config,'state_dir':self.d},clock=lambda:NOW);self.assertEqual(r['odczyty']['stan'],'odczytano');self.assertEqual(r['odczyty']['odczyty'],0);self.assertEqual(r['alarmy']['stan'],'nie_skonfigurowano')

class V178(Temp):
    def test_labels(self):h=panel.render(ov.overview(cli.ROOT,{}));self.assertIn('Najpierw alarm iPhone',h);self.assertIn('Nie skonfigurowano',h);self.assertIn('default-src',h);self.assertNotIn('<script',h)
    def test_escaping(self):r=ov.overview(cli.ROOT,{});r['priorytet_M1']='<script>';self.assertIn('&lt;script&gt;',panel.render(r));self.assertNotIn('<script',panel.render(r))
    def test_write_guard(self):
        r=ov.overview(cli.ROOT,{});p=self.d/'out.html';self.assertRaises(ValueError,panel.save,p,r);self.assertRaises(ValueError,panel.save,p,r,protected=(self.d,),approved=True);self.assertFalse(p.exists());panel.save(p,r,approved=True);self.assertRaises(FileExistsError,panel.save,p,r,approved=True)
    def test_reject_live(self):r=ov.overview(cli.ROOT,{});r['wysylka']=True;self.assertRaises(ValueError,panel.render,r)

class V179(Sample):
    def call(self,*args,**kw):return subprocess.run([sys.executable,'-B','-m','jarvis_hw.desk_v179',*map(str,args)],capture_output=True,text=True,timeout=20,**kw)
    def test_real_demo(self):r=self.call('demo');self.assertEqual(r.returncode,0,r.stderr);x=json.loads(r.stdout);self.assertEqual(x['messages'],['normal','urgent']);self.assertFalse(x['notifications_sent'])
    def test_menu_m1(self):r=self.call('menu',input='1\n');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('Odbiór M1',r.stdout);self.assertIn('push-normal',r.stdout);self.assertIn('"wysylka": false',r.stdout)
    def test_menu_cancel(self):r=self.call('menu',input='0\n');self.assertEqual(r.returncode,0);self.assertIn('zakonczono',r.stdout)
    def test_missing(self):r=self.call('catalog');self.assertEqual(r.returncode,2);self.assertEqual(json.loads(r.stdout)['wymagane'],['repo'])
    def test_catalog_dispatch(self):p,*_=self.sample();r=self.call('catalog','--repo',p,'--query','HOT wheels');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['matched'],1)
    def test_html_cli(self):p=self.dir/'out.html';r=self.call('html','--out',p);self.assertEqual(r.returncode,1);self.assertFalse(p.exists());r=self.call('html','--out',p,'--approve-export');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('Odczyt offline',p.read_text())
    def test_live_rejected(self):r=self.call('push-normal');self.assertEqual(r.returncode,2);self.assertNotIn('accepted',r.stdout)
