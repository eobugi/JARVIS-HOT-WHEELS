import copy,csv,io,json,os,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
from jarvis_hw import auction_source_v120 as s,auction_alert_v121 as a,auction_state_v122 as j,auction_panel_v123 as p,auction_workbench_v124 as w
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest

CAP='2026-12-11T09:00:00+01:00';NOW='2026-12-11T09:00:01+01:00';END='2026-12-11T09:10:00+01:00'
CAP2='2026-12-11T09:08:30+01:00';NOW2='2026-12-11T09:08:31+01:00';CAP3='2026-12-11T09:09:00+01:00';NOW3='2026-12-11T09:09:01+01:00'
PROFILE=dict(policy=dict(phrases=['Hot Wheels Sammlung','Konvolut'],max_total_cents=5000,min_quantity=10,within_seconds=3600,max_snapshot_age_seconds=300),windows_seconds=[900,120])
ROW=['123456789012','Hot Wheels Sammlung','auction','active','EUR','4000','500','25',END]

def raw(rows=None):
    f=io.StringIO(newline='');w=csv.writer(f);w.writerow(s.FIELDS);w.writerows([ROW] if rows is None else rows);return f.getvalue().encode()
def packet(cap=CAP,rows=None,source='synthetic_fixture'):return s.pack(raw(rows),cap,source)
def row(**kw):
    r=dict(zip(s.FIELDS,ROW));r.update(kw);return [r[k] for k in s.FIELDS]

class V120(unittest.TestCase):
    def test_roundtrip(self):
        x=packet();self.assertEqual(s.verify(x)['rows'][0]['bid_cents'],4000);self.assertEqual(x['raw_sha256'],digest(raw()));self.assertFalse(x['source_verified'])
    def test_unknown_values(self):
        x=packet(rows=[row(bid_cents='',shipping_cents='',declared_quantity='',ends_at='')]);self.assertIsNone(s.verify(x)['rows'][0]['shipping_cents'])
    def test_wrong_header(self):
        with self.assertRaises(ValueError):s.pack(raw().replace(b'bid_cents',b'price_eur'),CAP,'manual_review')
    def test_duplicate_listing(self):
        with self.assertRaises(ValueError):packet(rows=[ROW,ROW])
    def test_wrong_currency(self):
        with self.assertRaises(ValueError):packet(rows=[row(currency='USD')])
    def test_non_integer_money(self):
        for x in ('4.00','-1','1,00',' 4','0004'):
            with self.subTest(x=x),self.assertRaises(ValueError):packet(rows=[row(bid_cents=x)])
    def test_tampered_snapshot(self):
        x=packet();x['snapshot']['rows'][0]['bid_cents']=100;x['snapshot_sha256']=digest(encoded(x['snapshot']))
        with self.assertRaises(ValueError):s.verify(x)
    def test_tampered_raw(self):
        x=packet();x['raw_b64']='!!!!'
        with self.assertRaises(ValueError):s.verify(x)
    def test_quoted_unicode_bom(self):
        title='Hot Wheels Sammlung, "schön"';x=s.pack(b'\xef\xbb\xbf'+raw([row(title=title)]),CAP,'manual_review');self.assertEqual(s.verify(x)['rows'][0]['title'],title)
    def test_not_verified(self):
        x=packet();x['source_verified']=True
        with self.assertRaises(ValueError):s.verify(x)
    def test_no_timezone(self):
        with self.assertRaises(ValueError):packet(cap='2026-12-11T09:00:00')

class V121(unittest.TestCase):
    def plan(self,cap=CAP,now=NOW,rows=None,prior=(),profile=PROFILE):return a.plan(s.verify(packet(cap,rows)),profile,now,prior_intents=prior)
    def test_normal(self):
        x=self.plan();e=x['intents'][0];self.assertEqual(e['priority'],'normal');self.assertEqual(e['delivery_status'],'not_sent');self.assertFalse(x['notifications_sent'])
    def test_urgent_escalation(self):
        x=self.plan();y=self.plan(CAP2,NOW2,prior=x['intents']);self.assertEqual(y['intents'][0]['priority'],'urgent');self.assertNotEqual(x['intents'][0]['event_id'],y['intents'][0]['event_id'])
    def test_dedup(self):
        x=self.plan();self.assertEqual(self.plan(prior=x['intents'])['intents'],[])
    def test_urgent_initial_only_one(self):
        x=self.plan(CAP2,NOW2);self.assertEqual(len(x['intents']),1);self.assertEqual(x['intents'][0]['window_seconds'],120)
    def test_no_downgrade_after_extension(self):
        x=self.plan(CAP2,NOW2);self.assertEqual(self.plan(CAP3,NOW3,[row(ends_at='2026-12-11T09:20:00+01:00')],x['intents'])['intents'],[])
    def test_missing_cost_no_alert(self):self.assertEqual(self.plan(rows=[row(shipping_cents='')])['intents'],[])
    def test_over_limit_no_alert(self):self.assertEqual(self.plan(rows=[row(bid_cents='5000')])['intents'],[])
    def test_stale(self):
        with self.assertRaises(ValueError):self.plan(now=NOW2)
    def test_invalid_windows(self):
        for windows in ([120,900],[900,900],[True],[3601],[]):
            with self.subTest(windows=windows),self.assertRaises(ValueError):self.plan(profile=dict(PROFILE,windows_seconds=windows))
    def test_wrong_prior_profile(self):
        x=self.plan();profile=dict(PROFILE,windows_seconds=[600,60]);
        with self.assertRaises(ValueError):self.plan(prior=x['intents'],profile=profile)
    def test_different_listing(self):
        x=self.plan();y=self.plan(rows=[row(id='123456789013')],prior=x['intents']);self.assertEqual(len(y['intents']),1)
    def test_no_alert_before_window(self):self.assertEqual(self.plan(rows=[row(ends_at='2026-12-11T09:30:00+01:00')])['intents'],[])

class V122(unittest.TestCase):
    def setUp(self):self.t=tempfile.TemporaryDirectory();self.db=Path(self.t.name)/'watch.db'
    def tearDown(self):self.t.cleanup()
    def run1(self):return j.ingest(self.db,packet(),PROFILE,NOW)
    def run2(self):return j.ingest(self.db,packet(CAP2),PROFILE,NOW2)
    def test_restart_and_escalate(self):
        self.run1();self.run2();x=j.audit(self.db);self.assertEqual(len(x['runs']),2);self.assertEqual([e['priority'] for e in x['intents']],['normal','urgent'])
    def test_idempotent(self):
        x=self.run1();y=self.run1();self.assertTrue(y['replayed']);self.assertEqual(x['sha256'],y['sha256']);self.assertEqual(len(j.audit(self.db)['runs']),1)
    def test_reject_old(self):
        self.run1();self.run2()
        with self.assertRaises(ValueError):self.run1()
        self.assertEqual(len(j.audit(self.db)['runs']),2)
    def test_conflicting_capture(self):
        self.run1()
        with self.assertRaises(ValueError):j.ingest(self.db,packet(rows=[row(bid_cents='2000')]),PROFILE,NOW)
        self.assertEqual(len(j.audit(self.db)['runs']),1)
    def test_mixed_source(self):
        self.run1()
        with self.assertRaises(ValueError):j.ingest(self.db,packet(CAP2,source='manual_review'),PROFILE,NOW2)
    def test_changed_profile(self):
        self.run1()
        with self.assertRaises(ValueError):j.ingest(self.db,packet(CAP2),dict(PROFILE,windows_seconds=[600,120]),NOW2)
    def test_missing_then_returns(self):
        self.run1();j.ingest(self.db,packet(CAP2,[]),PROFILE,NOW2);j.ingest(self.db,packet(CAP3),PROFILE,NOW3);self.assertEqual(len(j.audit(self.db)['intents']),2)
    def test_tamper_payload(self):
        self.run1()
        with closing(sqlite3.connect(self.db)) as c, c:c.execute("UPDATE runs SET payload=? WHERE seq=1",(b'{}',))
        with self.assertRaises(ValueError):j.audit(self.db)
    def test_tamper_rehash(self):
        self.run1()
        with closing(sqlite3.connect(self.db)) as c, c:
            rec=json.loads(c.execute('SELECT payload FROM runs').fetchone()[0]);rec['result']['notifications_sent']=True;b=encoded(rec);c.execute('UPDATE runs SET payload=?,sha=?',(b,digest(b)))
        with self.assertRaises(ValueError):j.audit(self.db)
    def test_unrelated_db_unchanged(self):
        with closing(sqlite3.connect(self.db)) as c, c:c.execute('CREATE TABLE production (data TEXT)')
        b=self.db.read_bytes()
        with self.assertRaises(ValueError):self.run1()
        self.assertEqual(self.db.read_bytes(),b)
    def test_failed_first_rollback(self):
        with self.assertRaises(ValueError):j.ingest(self.db,packet(),PROFILE,NOW2)
        self.run1();self.assertEqual(len(j.audit(self.db)['runs']),1)
    def test_missing_file_no_creation(self):
        with self.assertRaises(ValueError):j.audit(self.db)
        self.assertFalse(self.db.exists())
    def test_sequence_gap(self):
        self.run1();self.run2()
        with closing(sqlite3.connect(self.db)) as c, c:c.execute('DELETE FROM runs WHERE seq=1')
        with self.assertRaises(ValueError):j.audit(self.db)
    def test_tail_truncation_with_external_anchor(self):
        self.run1();x=self.run2()
        with closing(sqlite3.connect(self.db)) as c, c:c.execute('DELETE FROM runs WHERE seq=2')
        self.assertEqual(len(j.audit(self.db)['runs']),1)
        with self.assertRaises(ValueError):j.audit(self.db,expected_head=x['sha256'])
    def test_read_only_audit(self):
        self.run1();b=self.db.read_bytes();self.db.chmod(0o400);j.audit(self.db);self.assertEqual(self.db.read_bytes(),b)

class V123(unittest.TestCase):
    def setUp(self):self.t=tempfile.TemporaryDirectory();self.db=Path(self.t.name)/'a.db'
    def tearDown(self):self.t.cleanup()
    def test_synthetic_and_not_sent(self):
        j.ingest(self.db,packet(),PROFILE,NOW);h=p.render(self.db);self.assertIn('DANE SYNTETYCZNE',h);self.assertIn('Nie wysłano powiadomień',h);self.assertIn('45,00 EUR',h)
    def test_html_injection(self):
        j.ingest(self.db,packet(rows=[row(title='Hot Wheels Sammlung <script>alert(1)</script>')]),PROFILE,NOW);h=p.render(self.db);self.assertNotIn('<script>',h);self.assertIn('&lt;script&gt;',h)
    def test_unknown_not_zero(self):
        j.ingest(self.db,packet(rows=[row(shipping_cents='',declared_quantity='')]),PROFILE,NOW);h=p.render(self.db);self.assertIn('Koszt z wysyłką: nieznany',h);self.assertIn('Deklarowana liczba: nieznana',h)
    def test_no_live_controls(self):
        j.ingest(self.db,packet(),PROFILE,NOW);h=p.render(self.db);self.assertNotIn('<form',h);self.assertNotIn('<a ',h);self.assertIn('default-src',h)
    def test_escalation_history(self):
        j.ingest(self.db,packet(),PROFILE,NOW);j.ingest(self.db,packet(CAP2),PROFILE,NOW2);h=p.render(self.db);self.assertIn('Pilny',h);self.assertIn('Zwykły',h)

class V124(unittest.TestCase):
    def setUp(self):self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.db=self.root/'journal.db';self.c=self.root/'input.csv';self.c.write_bytes(raw());self.profile=self.root/'profile.json';self.profile.write_bytes(encoded(PROFILE));self.p=self.root/'packet.json';self.html=self.root/'panel.html'
    def tearDown(self):self.t.cleanup()
    def cli(self,*args,ok=True):
        r=subprocess.run([sys.executable,'-m','jarvis_hw.auction_workbench_v124',*map(str,args)],capture_output=True,text=True,timeout=15);self.assertEqual(r.returncode==0,ok,r.stderr);return r
    def imp(self):return self.cli('import-csv','--csv',self.c,'--captured-at',CAP,'--source','synthetic_fixture','--out',self.p)
    def run_ingest(self):return self.cli('ingest','--packet',self.p,'--profile',self.profile,'--as-of',NOW,'--db',self.db)
    def test_complete_cli(self):
        self.imp();x=json.loads(self.run_ingest().stdout);self.assertFalse(x['replayed']);self.assertTrue(json.loads(self.run_ingest().stdout)['replayed']);y=json.loads(self.cli('audit','--db',self.db).stdout);self.assertEqual((y['runs'],y['intents']),(1,1));self.cli('panel','--db',self.db,'--out',self.html);self.assertIn('DANE SYNTETYCZNE',self.html.read_text())
    def test_no_overwrite_import(self):
        self.imp();b=self.p.read_bytes();self.cli('import-csv','--csv',self.c,'--captured-at',CAP2,'--source','synthetic_fixture','--out',self.p,ok=False);self.assertEqual(self.p.read_bytes(),b)
    def test_no_overwrite_panel(self):
        self.imp();self.run_ingest();self.html.write_text('keep');self.cli('panel','--db',self.db,'--out',self.html,ok=False);self.assertEqual(self.html.read_text(),'keep')
    def test_duplicate_json_keys(self):
        self.p.write_text('{"a":1,"a":2}')
        with self.assertRaises(ValueError):w.load(self.p)
    def test_nonfinite_json(self):
        self.p.write_text('{"a":NaN}')
        with self.assertRaises(ValueError):w.load(self.p)
    def test_no_audit_creation(self):
        self.cli('audit','--db',self.db,ok=False);self.assertFalse(self.db.exists())
