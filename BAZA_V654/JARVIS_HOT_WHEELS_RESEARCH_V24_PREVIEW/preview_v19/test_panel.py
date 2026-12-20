import unittest,copy,threading,urllib.request,urllib.error,urllib.parse,json
from pathlib import Path
from preview_v18.test_workflow import Case,resolve,real_scope,DAY
from preview_v19.workspace import create,COST_FIELDS,Workspace
from preview_v19.panel import Server,home,rowpage,researchpage,forecastpage
from preview_v18 import workflow as w

class ProjectCase(Case):
    def setUp(self):
        super().setUp();self.ws=create(self.root/'project',[self.folder],100);self.s=self.ws.load();self.id=self.s['lot']['rows'][0]['id'];self.fields={k:self.s['lot']['rows'][0][k] for k in (*w.FIELDS,'status','duplicate_of')}
    def resolved(self):
        f=resolve(dict(self.fields));return self.ws.edit(0,self.id,f,True)
    def report(self):self.resolved();return self.ws.add_report(1,self.id,real_scope(),['2','10'],True)
    def params(self):return {k:'0' for k in COST_FIELDS}|dict(as_of=DAY,days='90',sell_percent='100',discount_percent='0')

class Persistence(ProjectCase):
    def test_snapshot(self):self.assertEqual(self.s['revision'],0);self.assertEqual(self.s['lot'],self.lot);self.assertEqual(len(self.ws.versions()),1)
    def test_copied_sources(self):
        (self.folder/'scan.json').write_text('{}');self.assertEqual(self.ws.load(),self.s)
    def test_tampered_copy(self):
        (self.ws.folders()[0]/'scan.json').write_text('{}')
        with self.assertRaises(ValueError):self.ws.load()
    def test_no_overwrite(self):
        with self.assertRaises(ValueError):create(self.ws.path,[self.folder],100)
    def test_revision_and_restore(self):
        self.resolved();s=self.ws.restore(1,0,True);self.assertEqual(s['revision'],2);self.assertEqual(s['lot'],self.s['lot']);self.assertEqual(len(self.ws.versions()),3)
    def test_stale(self):
        self.resolved()
        with self.assertRaises(ValueError):self.ws.edit(0,self.id,self.fields)
        self.assertEqual(len(self.ws.versions()),2)
    def test_restore_unconfirmed(self):
        self.resolved()
        with self.assertRaises(ValueError):self.ws.restore(1,0,False)

class Review(ProjectCase):
    def test_source_display(self):
        p=rowpage(self.ws,self.s,'token',self.id);self.assertIn('data:image/jpeg;base64,',p);self.assertIn('Ford GT40',p);self.assertIn('Całe zdjęcie',p)
    def test_correct_pending(self):
        f=self.fields|dict(casting='Ford GT',evidence='Sprawdzono zdjęcie');s=self.ws.edit(0,self.id,f);self.assertEqual(s['lot']['rows'][0]['casting'],'Ford GT');self.assertEqual(s['lot']['rows'][0]['reviewed_name'],'Ford GT40');self.assertEqual(w.queue(s['lot']),[])
    def test_no_note(self):
        with self.assertRaises(ValueError):self.ws.edit(0,self.id,self.fields|dict(casting='Ford GT'))
    def test_confirm_required(self):
        with self.assertRaises(ValueError):self.ws.edit(0,self.id,resolve(dict(self.fields)))
        self.assertEqual(len(self.ws.versions()),1)
    def test_incomplete_variant(self):
        with self.assertRaises(ValueError):self.ws.edit(0,self.id,resolve(dict(self.fields),color=''),True)
    def test_exact_variant(self):self.assertEqual(w.queue(self.resolved()['lot'])[0]['code'],'GRX22')
    def test_xss(self):
        s=self.ws.edit(0,self.id,self.fields|dict(casting='<script>alert(1)</script>',evidence='test'));p=home(self.ws,s,'token');self.assertNotIn('<script>',p);self.assertIn('&lt;script&gt;',p)

class Market(ProjectCase):
    def test_preview(self):
        s=self.resolved();p=researchpage(s,'token',self.id,real_scope());self.assertIn('name="selected"',p);self.assertIn('Potwierdzam zgodność',p);self.assertEqual(len(self.ws.versions()),2)
    def test_save(self):s=self.report();self.assertEqual(s['reports'][0]['review']['weighted_mean_item_eur'],'4.53');self.assertFalse(s['reports'][0]['review']['verified'])
    def test_unconfirmed(self):
        self.resolved()
        with self.assertRaises(ValueError):self.ws.add_report(1,self.id,real_scope(),['2','10'],False)
    def test_report_duplicate(self):
        self.report()
        with self.assertRaises(ValueError):self.ws.add_report(2,self.id,real_scope(),['2','10'],True)
    def test_change_with_report(self):
        s=self.report();r=s['lot']['rows'][0];f={k:r[k] for k in self.fields}|dict(color='white')
        with self.assertRaises(ValueError):self.ws.edit(2,self.id,f,True)
        self.assertEqual(len(self.ws.versions()),3)
    def test_remove_preserves_history(self):
        self.report();s=self.ws.remove_report(2,self.id,True);self.assertFalse(s['reports']);self.assertIn('weighted_mean_item_eur',self.ws.versions()[2].read_text())

class Forecast(ProjectCase):
    def test_missing_prices(self):
        s=self.report();r=self.ws.forecast(s,self.params());self.assertEqual(r['coverage']['priced'],1);self.assertIsNone(r['full_ceiling_eur']);self.assertIn('ZABLOKOWANY',forecastpage(self.ws,s,self.params()))
    def test_cost_required(self):
        p=self.params();p.pop('purchase')
        with self.assertRaises(ValueError):self.ws.forecast(self.s,p)
    def test_no_price(self):self.assertIsNone(self.ws.forecast(self.s,self.params())['partial_ceiling_eur'])
    def test_invalid_fee(self):
        with self.assertRaises(ValueError):self.ws.forecast(self.s,self.params()|dict(fee_percent='100'))

class HTTP(ProjectCase):
    def setUp(self):
        super().setUp();self.server=Server(self.ws);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.close_server);self.url='http://'+self.server.host
    def close_server(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def req(self,path='/',data=None,headers=None):
        body=urllib.parse.urlencode(data,doseq=True).encode() if data is not None else None
        req=urllib.request.Request(self.url+path,data=body,headers=headers or {})
        try:r=urllib.request.urlopen(req,timeout=10)
        except urllib.error.HTTPError as ex:r=ex
        with r:return r.status,r.read(),r.headers
    def action(self,a,**fields):return self.req('/action',dict(action=a,revision=0,csrf=self.server.token)|fields)
    def test_get_home(self):status,b,h=self.req();self.assertEqual(status,200);self.assertIn(b'JARVIS V19',b);self.assertIn('frame-ancestors',h['Content-Security-Policy'])
    def test_filter(self):
        self.assertIn(b'Sprawd',self.req('/?status=pending')[1]);self.assertNotIn(b'Ford GT40',self.req('/?status=distinct')[1]);self.assertEqual(self.req('/?status=bad')[0],400)
    def test_incomplete_post(self):self.assertEqual(self.action('edit',id=self.id)[0],400);self.assertEqual(len(self.ws.versions()),1)
    def test_export(self):status,b,h=self.req('/export');self.assertEqual(json.loads(b),self.s);self.assertIn('attachment',h['Content-Disposition'])
    def test_photo(self):status,b,h=self.req('/photo?'+urllib.parse.urlencode({'id':self.id}));self.assertEqual(status,200);self.assertEqual(h['Content-Type'],'image/png')
    def test_csrf(self):self.assertEqual(self.action('edit',csrf='bad')[0],403);self.assertEqual(len(self.ws.versions()),1)
    def test_host(self):self.assertEqual(self.req(headers={'Host':'evil.test'})[0],403)
    def test_origin(self):self.assertEqual(self.req('/action',{'csrf':self.server.token},headers={'Origin':'https://evil.test'})[0],403)
    def test_save_http(self):
        status,b,h=self.action('edit',id=self.id,confirm='yes',**resolve(dict(self.fields)));self.assertEqual(status,200);self.assertEqual(self.ws.load()['revision'],1);self.assertIn(b'GRX22',b)
    def test_forecast_http(self):status,b,h=self.action('forecast',**self.params());self.assertEqual(status,200);self.assertIn(b'ZABLOKOWANY',b);self.assertEqual(len(self.ws.versions()),1)
    def test_report_http(self):
        self.resolved();status,b,h=self.action('report',revision=1,sku=self.id,raw=real_scope(),selected=['2','10'],confirm='yes');self.assertEqual(status,200);self.assertEqual(len(self.ws.load()['reports']),1)
