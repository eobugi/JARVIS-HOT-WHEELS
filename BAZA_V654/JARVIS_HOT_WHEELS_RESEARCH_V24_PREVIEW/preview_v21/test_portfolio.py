import json,threading,urllib.request,urllib.error,urllib.parse
from preview_v20.test_workbench import Case
from preview_v20.workspace import clone
from preview_v21.portfolio import Portfolio
from preview_v21.panel import Server
class Test(Case):
    def setUp(self):
        super().setUp();self.other=clone(self.old.path,self.root/'other');self.a=self.scenario('A');self.b=self.other.save_scenario(0,'B',self.params());self.port=Portfolio([self.ws.path,self.other.path]);self.ids=list(self.port.projects)
    def test_summary(self):
        r=self.port.summary();self.assertEqual(len(r),2);self.assertEqual(r[0]['declared'],100);self.assertFalse(r[0]['live_prices_verified'])
    def test_compare(self):self.assertEqual(len(self.port.compare([self.ids[0]+':'+self.a['id'],self.ids[1]+':'+self.b['id']])['rows']),2)
    def test_duplicate(self):self.assertRaises(ValueError,Portfolio,[self.ws.path]*2)
    def test_unknown(self):self.assertRaises(ValueError,self.port.get,'../other')
    def test_empty(self):self.assertRaises(ValueError,self.port.compare,[])
    def test_duplicate_selection(self):self.assertRaises(ValueError,self.port.compare,[self.ids[0]+':'+self.a['id']]*2)
    def test_stale(self):self.add();self.assertTrue(self.port.summary()[0]['scenarios'][0]['stale'])
    def test_symlink(self):
        p=self.root/'link';p.symlink_to(self.ws.path);self.assertRaises(ValueError,Portfolio,[p])
class HTTP(Test):
    def setUp(self):
        super().setUp();self.server=Server(self.port);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.close);self.url='http://'+self.server.host
    def close(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def req(self,path,data=None,headers=None):
        q=urllib.request.Request(self.url+path,data=urllib.parse.urlencode(data,doseq=True).encode() if data is not None else None,headers=headers or {})
        try:r=urllib.request.urlopen(q,timeout=10)
        except urllib.error.HTTPError as ex:r=ex
        with r:return r.status,r.read()
    def act(self,a,**fields):return self.req('/portfolio/action',dict(action=a,csrf=self.server.token)|fields)
    def test_panel(self):self.assertIn(b'Portfel V21',self.req('/')[1]);self.assertIn(b'Por\xc3\xb3wnaj r\xc3\xb3\xc5\xbcne kolekcje',self.req('/portfolio')[1])
    def test_export(self):self.assertEqual(len(json.loads(self.req('/portfolio.json')[1])['projects']),2)
    def test_switch(self):
        token=self.server.token;self.assertEqual(self.act('switch',project=self.ids[1])[0],200);self.assertNotEqual(token,self.server.token);self.assertTrue(self.server.ws.path.samefile(self.other.path))
        self.assertEqual(self.req('/v20/action',dict(action='quantity',revision=0,csrf=token,quantity=78,confirm='yes'))[0],403);self.assertEqual(self.other.load()['revision'],0)
    def test_switch_parent_alias(self):
        alias=self.root/'parent_alias';alias.symlink_to(self.root, target_is_directory=True)
        aliased=alias/self.other.path.name
        self.assertNotEqual(aliased,self.other.path)
        self.assertTrue(aliased.samefile(self.other.path))
        port=Portfolio([self.ws.path,aliased])
        self.assertEqual(list(port.projects),self.ids)
        self.assertRaises(ValueError,Portfolio,[self.other.path,aliased])
        self.assertEqual(self.act('switch',project=self.ids[1])[0],200)
        self.assertTrue(self.server.ws.path.samefile(aliased))
        self.assertEqual(self.other.load()['revision'],0)
    def test_compare_http(self):self.assertIn(b'ZABLOKOWANY',self.act('compare',selected=[self.ids[0]+':'+self.a['id'],self.ids[1]+':'+self.b['id']])[1])
    def test_csrf(self):self.assertEqual(self.act('switch',csrf='bad',project=self.ids[1])[0],403)
    def test_origin(self):self.assertEqual(self.req('/portfolio/action',dict(csrf=self.server.token),{'Origin':'https://example.com'})[0],403)
    def test_path(self):self.assertEqual(self.act('switch',project=str(self.other.path))[0],400)
