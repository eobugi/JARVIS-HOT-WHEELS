import base64, json, sqlite3, subprocess, sys
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from jarvis_hw import market_delivery_v394 as d, delivery_queue_v125 as q, market_changes_v354 as market, review_monitor_v384 as review
from jarvis_hw.transfer import encoded
from test_v385_389 import Setup
import test_v350_354 as f
import test_v320_324 as s

class Base(Setup):
    def setUp(self):
        super().setUp();self.out=Path(self.tmp.name)/'simulation.db';d.initialize(self.out)
    def prime_delivery(self):
        old=self.old('8');self.reg(old);self.run_new(old,self.confirm(old));return self.run_new(self.c,self.confirm(self.c))
    def auction(self,urgent=False):
        if urgent:self.policy['urgent_seconds']=3600
        _,b,now=s.fixture();ev=b['evidence'];cap=market.intake(base64.b64decode(ev['raw_b64']),ev['captured_at'],now,'synthetic_fixture','auction-test');review.register(self.registry,cap,f.ID,self.d,self.decision,now,listing_confirmed=True);self.cycle_new(cap,self.confirm(cap,now=now),now=now,auction_evidence={f.ID:ev});return now
    def entries(self):return [r for r in q.rows(self.out) if r['id']!=d.MARKER['event_id']]
    def alter(self,fn):
        with closing(sqlite3.connect(self.j)) as db,db:
            at,raw=db.execute('SELECT at,report FROM cycles ORDER BY at DESC LIMIT 1').fetchone();r=json.loads(raw);fn(r);db.execute('UPDATE cycles SET report=? WHERE at=?',(encoded(r),at))
class V390(Base):
    def test_committed(self):self.prime_delivery();self.assertEqual(len(d.head(self.j)[1]['proposed']),1)
    def test_ledger_mismatch(self):
        self.prime_delivery();self.alter(lambda r:r['proposed'].clear());self.assertRaises(ValueError,d.head,self.j)
    def test_reviewed_blocked(self):
        self.prime_delivery();self.alter(lambda r:r.update(sold_vault_mode='reviewed'));self.assertRaises(ValueError,d.head,self.j)
    def test_no_cycle(self):self.assertRaises(ValueError,d.head,self.j)
    def test_reviewed_status_preserves_raw(self):
        now=self.auction(True);cap,r,_=d.head(self.j);self.assertEqual(cap['snapshot']['rows'][0]['status'],'unknown');self.assertEqual(r['reviewed_active_auction_ids'],[f.ID]);self.assertEqual(r['proposed'][0]['category'],'urgent')
    def test_no_review_no_active(self):
        _,b,now=s.fixture();ev=b['evidence'];cap=market.intake(base64.b64decode(ev['raw_b64']),ev['captured_at'],now,'synthetic_fixture','auction-test');r=self.cycle_new(cap,{},now=now);self.assertEqual(r['reviewed_active_auction_ids'],[]);self.assertEqual(r['proposed'],[])
class V391(Base):
    def test_fixed_message(self):
        self.prime_delivery();i=d.intents(self.j,f.NOW)[0];self.assertIn('12.00 EUR',i['message']);self.assertIn('5.00 EUR',i['message']);self.assertIn('https://www.ebay.de/itm/'+f.ID,i['message']);self.assertEqual(i['sound'],'cashregister');self.assertIn('SYMULACJA',i['message'])
    def test_auction(self):
        now=self.auction(True);i=d.intents(self.j,now)[0];self.assertEqual(i['priority'],'urgent');self.assertEqual(i['sound'],'magic')
    def test_tampered_profit(self):
        self.prime_delivery();self.alter(lambda r:r['proposed'][0].update(profit_before_tax_eur='1000'));self.assertRaises(ValueError,d.intents,self.j,f.NOW)
    def test_stale(self):self.prime_delivery();self.assertRaises(ValueError,d.intents,self.j,'2026-12-11T09:02:00Z')
class V392(Base):
    def test_sync_once(self):self.prime_delivery();self.assertEqual(d.sync(self.out,self.j,f.NOW),1);self.assertEqual(d.sync(self.out,self.j,f.NOW),0);self.assertEqual(len(self.entries()),1)
    def test_missing_no_recreate(self):self.prime_delivery();self.out.unlink();self.assertRaises(ValueError,d.sync,self.out,self.j,f.NOW);self.assertFalse(self.out.exists())
    def test_existing_real_queue_rejected(self):
        self.prime_delivery();p=self.out.with_name('real.db');
        with q.db(p,initialize=True):pass
        self.assertRaises(ValueError,d.sync,p,self.j,f.NOW)
    def test_separate(self):self.prime_delivery();self.assertRaises(ValueError,d.sync,self.j,self.j,f.NOW)
class V393(Base):
    def test_mock_fixed(self):
        self.prime_delivery();i=d.intents(self.j,f.NOW)[0]
        with patch('urllib.request.build_opener',side_effect=AssertionError('No network')):self.assertEqual(d.simulate_transport(i,None)['state'],'accepted')
    def test_mock_urgent(self):
        now=self.auction(True);i=d.intents(self.j,now)[0];self.assertEqual(d.simulate_transport(i,60)['state'],'accepted')
    def test_mock_incoming(self):
        self.policy['exceptional_profit_cents']=2000;self.prime_delivery();i=d.intents(self.j,f.NOW)[0];self.assertEqual(i['sound'],'incoming');self.assertEqual(d.simulate_transport(i,None)['state'],'accepted')
class V394(Base):
    def test_full_dispatch(self):
        self.prime_delivery();d.sync(self.out,self.j,f.NOW);z=d.dispatch(self.out,self.j,f.NOW);self.assertEqual(z['results'][0]['state'],'simulated_accepted');self.assertFalse(z['notifications_sent']);self.assertFalse(z['physical_delivery_verified']);self.assertEqual(d.dispatch(self.out,self.j,f.NOW)['results'],[])
    def test_stale_after_claim(self):
        self.prime_delivery();d.sync(self.out,self.j,f.NOW);times=iter([f.NOW,'2026-12-11T09:02:00Z'])
        with patch.object(d,'simulate_transport',side_effect=AssertionError('Must not call')) as mock:
            z=d.dispatch(self.out,self.j,f.NOW,clock=lambda:next(times));mock.assert_not_called();self.assertEqual(z['results'][0]['state'],'simulated_expired')
    def test_unknown_not_retried(self):
        self.prime_delivery();d.sync(self.out,self.j,f.NOW)
        with patch.object(d,'simulate_transport',side_effect=RuntimeError('test')):self.assertEqual(d.dispatch(self.out,self.j,f.NOW)['results'][0]['state'],'simulated_unknown')
        self.assertEqual(d.dispatch(self.out,self.j,f.NOW)['results'],[])
    def test_new_head_blocks_old_alarm(self):
        old=self.old('8');self.reg(old);self.run_new(old,self.confirm(old));mid=self.middle();self.run_new(mid,self.confirm(mid));d.sync(self.out,self.j,f.NOW);self.run_new(self.c,{})
        self.assertEqual(d.dispatch(self.out,self.j,f.NOW)['results'][0]['state'],'simulated_expired')
    def test_urgent_end_to_end(self):
        now=self.auction(True);self.assertEqual(d.sync(self.out,self.j,now),1);self.assertEqual(d.dispatch(self.out,self.j,now)['results'][0]['state'],'simulated_accepted')
    def test_cli(self):
        self.prime_delivery();p=subprocess.run([sys.executable,'-B','-m','jarvis_hw.market_delivery_v394','sync','--queue',str(self.out),'--journal',str(self.j),'--now',f.NOW],capture_output=True);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(json.loads(p.stdout)['added'],1)
