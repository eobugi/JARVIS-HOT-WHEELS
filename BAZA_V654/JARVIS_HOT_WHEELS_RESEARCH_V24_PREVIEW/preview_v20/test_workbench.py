import unittest,json,threading,urllib.request,urllib.error,urllib.parse
from preview_v19.test_panel import ProjectCase
from preview_v19.workspace import Workspace as Old
from preview_v20.workspace import Workspace,clone,create,centered,compare
from preview_v20.panel import Server,photo
from preview_v18.test_workflow import resolve
from preview_v18 import workflow as w

class Case(ProjectCase):
    def setUp(self):
        super().setUp();self.old=self.ws;self.ws=clone(self.old.path,self.root/'v20');self.s=self.ws.load();self.photo=self.s['lot']['source_evidence'][0]['photo'];self.box=[.8,.8,.9,.9]
    def add(self):return self.ws.add_box(0,self.photo,self.box,True,True)
    def scenario(self,name='Pociąg',params=None):return self.ws.save_scenario(self.ws.load()['revision'],name,params or self.params())

class Regions(Case):
    def test_clone(self):self.assertEqual(self.old.load(),self.ws.load());self.assertNotEqual(self.old.path,self.ws.path)
    def test_add(self):
        s=self.add();r=s['lot']['rows'][-1];self.assertEqual(r['status'],'pending');self.assertEqual(r['box'],self.box);self.assertEqual(len(self.old.load()['lot']['rows']),len(self.s['lot']['rows']));self.assertEqual(w.queue(s['lot']),[])
    def test_no_confirm(self):
        with self.assertRaises(ValueError):self.ws.add_box(0,self.photo,self.box)
    def test_bad_box(self):
        with self.assertRaises(ValueError):self.ws.add_box(0,self.photo,[0,0,2,2],True)
    def test_exact_duplicate(self):
        with self.assertRaises(ValueError):self.ws.add_box(0,self.photo,self.s['lot']['rows'][0]['box'],True,True)
    def test_overlap(self):
        a=self.s['lot']['rows'][0]['box'];b=[a[0],a[1],(a[0]+a[2])/2,a[3]]
        with self.assertRaises(ValueError):self.ws.add_box(0,self.photo,b,True)
        self.ws.add_box(0,self.photo,b,True,True)
    def test_center(self):self.assertEqual(centered(0,0,100,100,20,20),[0,0,.1,.1])
    def test_center_invalid(self):
        with self.assertRaises(ValueError):centered(100,0,100,100,20,20)
    def test_restore(self):self.add();self.assertEqual(self.ws.restore(1,0,True)['lot'],self.s['lot'])
    def test_source_change(self):
        self.add();(self.ws.folders()[0]/'scan.json').write_text('{}')
        with self.assertRaises(ValueError):self.ws.load()
    def test_original_missing(self):
        with self.assertRaises(ValueError):self.ws.change(0,lambda s:s['lot']['rows'].pop())
    def test_resolve_added(self):
        s=self.add();r=s['lot']['rows'][-1];fields={k:r[k] for k in (*w.FIELDS,'status','duplicate_of')};s=self.ws.edit(1,r['id'],resolve(fields),True);self.assertEqual(len(w.queue(s['lot'])),1)
    def test_quantity(self):self.assertEqual(self.ws.quantity(0,78,True)['lot']['declared_quantity'],78)
    def test_quantity_invalid(self):
        with self.assertRaises(ValueError):self.ws.quantity(0,0,True)
    def test_quantity_unconfirmed(self):
        with self.assertRaises(ValueError):self.ws.quantity(0,78)
    def test_clone_existing(self):
        with self.assertRaises(ValueError):clone(self.old.path,self.ws.path)
    def test_create(self):self.assertEqual(create(self.root/'new',[self.folder],78).load()['lot']['declared_quantity'],78)
class Scenarios(Case):
    def test_save(self):r=self.scenario();self.assertIsNone(r['result']['full_ceiling_eur']);self.assertFalse(r['stale']);self.assertEqual(self.ws.scenario(r['id']),r)
    def test_idempotent(self):self.assertEqual(self.scenario(),self.scenario());self.assertEqual(len(self.ws.scenarios()),1)
    def test_stale(self):r=self.scenario();self.add();self.assertTrue(self.ws.scenario(r['id'])['stale'])
    def test_old_unchanged(self):self.scenario();self.assertEqual(len(self.old.versions()),1);self.assertFalse((self.old.path/'scenarios').exists())
    def test_name(self):
        with self.assertRaises(ValueError):self.scenario(' ')
    def test_stale_save(self):
        self.add()
        with self.assertRaises(ValueError):self.ws.save_scenario(0,'A',self.params())
    def test_tamper(self):r=self.scenario();(self.ws.scenario_dir()/(r['id']+'.json')).write_text('{}');self.assertRaises(ValueError,self.ws.scenario,r['id'])
    def test_with_prices(self):self.report();r=self.scenario();self.assertEqual(r['result']['coverage']['priced'],1);self.assertIsNone(r['result']['full_ceiling_eur'])
    def test_cost_variants(self):a=self.scenario('A');b=self.scenario('B',self.params()|{'purchase':'50'});r=compare([(self.ws,a['id']),(self.ws,b['id'])]);self.assertEqual(r['rows'][1]['profit'],'-50.00');self.assertIsNone(r['ranking'])
    def test_cross_project(self):a=self.scenario();other=clone(self.old.path,self.root/'other');b=other.save_scenario(0,'B',self.params()|{'days':'30'});r=compare([(self.ws,a['id']),(other,b['id'])]);self.assertFalse(r['comparable_horizon']);self.assertEqual(len(r['rows']),2)
    def test_duplicate_comparison(self):r=self.scenario();self.assertRaises(ValueError,compare,[(self.ws,r['id'])]*2)
class HTTP(Case):
    def setUp(self):
        super().setUp();self.server=Server(self.ws);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.close);self.url='http://'+self.server.host
    def close(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def req(self,path,data=None,headers=None):
        req=urllib.request.Request(self.url+path,data=urllib.parse.urlencode(data,doseq=True).encode() if data is not None else None,headers=headers or {})
        try:r=urllib.request.urlopen(req,timeout=10)
        except urllib.error.HTTPError as ex:r=ex
        with r:return r.status,r.read()
    def act(self,a,**fields):return self.req('/v20/action',dict(action=a,revision=0,csrf=self.server.token)|fields)
    def test_home(self):self.assertIn(b'Warsztat V20',self.req('/')[1]);self.assertIn(b'Zapisz scenariusz',self.req('/workbench')[1])
    def test_click(self):
        status,body=self.req('/add?photo='+self.photo);self.assertEqual(status,200);self.assertIn(b'type="image"',body)
        im=photo(self.ws,self.s,self.photo);status,body=self.act('box_preview',photo=self.photo,**{'point.x':im.width//2,'point.y':im.height//2,'wp':20,'hp':8});self.assertEqual(status,200);self.assertIn(b'Podgl',body);self.assertEqual(self.ws.load()['revision'],0)
    def test_save(self):self.assertEqual(self.act('box_save',photo=self.photo,box=json.dumps(self.box),confirm='yes',overlap='yes')[0],200);self.assertEqual(self.ws.load()['revision'],1)
    def test_csrf(self):self.assertEqual(self.act('quantity',csrf='bad',quantity=78,confirm='yes')[0],403)
    def test_origin(self):self.assertEqual(self.req('/v20/action',{'csrf':self.server.token},headers={'Origin':'https://example.com'})[0],403)
    def test_scenario_http(self):self.assertEqual(self.act('scenario',name='A',**self.params())[0],200);r=json.loads(self.req('/scenarios.json')[1]);self.assertEqual(len(r),1);self.assertIn(b'ZABLOKOWANY',self.act('compare',selected=r[0]['id'])[1])
    def test_old_row(self):self.add();r=self.ws.load()['lot']['rows'][-1];self.assertEqual(self.req('/row?'+urllib.parse.urlencode({'id':r['id']}))[0],200)
