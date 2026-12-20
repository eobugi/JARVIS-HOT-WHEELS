import copy,json,sqlite3,subprocess,sys
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import test_v390_394 as t
import test_v350_354 as f
import test_v320_324 as s
import test_v325_329 as c
from jarvis_hw import market_delivery_v434 as d,market_delivery_v394 as old,market_changes_v354 as market,market_panel_v359 as panel

class Base(t.Base):
    def setup_new(self,*,mid=True):
        cap=self.old('8');self.reg(cap);self.run_new(cap,self.confirm(cap));cap=self.middle() if mid else self.c;self.run_new(cap,self.confirm(cap));self.init_new()
    def init_new(self,now=f.NOW):
        self.new=Path(self.tmp.name)/'new.db';self.ctx=d.policy_context(self.db,s.C,s.P,c.P,self.policy,5000);d.initialize(self.new,self.j,self.ctx,now)
    def sync(self,now=f.NOW):return d.reconcile(self.new,self.j,self.ctx,now)
    def send(self,now=f.NOW,**kw):return d.dispatch(self.new,self.j,self.ctx,now,**kw)
    def hist(self):
        with closing(sqlite3.connect(self.new)) as db:return d.checked(db)
    def pending(self):return [r['intent'] for r in self.hist() if r['state']=='pending']
    def next_cycle(self,price='4',review=True):
        cap=f.capture(f.item(price));return self.run_new(cap,self.confirm(cap) if review else {})

class V430(Base):
    def test_exact_context(self):
        self.setup_new();bad=copy.deepcopy(self.ctx);bad['alarm_policy']['min_profit_cents']+=1
        self.assertRaises(ValueError,d.reconcile,self.new,self.j,bad,f.NOW);self.assertEqual(self.hist(),[])
    def test_existing_queue(self):
        self.setup_new();self.assertRaises(FileExistsError,d.initialize,self.new,self.j,self.ctx,f.NOW)
        self.assertRaises(ValueError,d.reconcile,self.out,self.j,self.ctx,f.NOW)
    def test_missing_queue(self):
        self.setup_new();self.new.unlink();self.assertRaises(ValueError,self.sync);self.assertFalse(self.new.exists())
    def test_stale(self):
        self.setup_new();self.sync();self.assertRaises(ValueError,self.send,'2026-12-11T09:05:00Z');self.assertEqual(len(self.pending()),1)
    def test_wrong_journal(self):
        self.setup_new();p=Path(self.tmp.name)/'other.db';p.write_bytes(self.j.read_bytes());self.assertRaises(ValueError,d.reconcile,self.new,p,self.ctx,f.NOW)
    def test_clock_backward(self):
        self.setup_new();self.sync();self.assertRaises(ValueError,self.sync,'2026-12-11T08:59:59Z')
class V431(Base):
    def test_carry_unchanged(self):
        self.setup_new();self.sync();i=self.pending()[0];z=self.next_cycle();self.assertEqual(z['proposed'],[]);self.assertEqual(self.sync()['updated'],1);j=self.pending()[0];self.assertNotEqual(i['head'],j['head']);self.assertEqual(i['current_total_cents'],j['current_total_cents']);self.assertEqual(self.send()['results'][0]['state'],'simulated_accepted')
    def test_lower_price(self):
        self.setup_new();self.sync();self.next_cycle('3');self.assertEqual(self.sync()['updated'],1);self.assertEqual(self.pending()[0]['current_total_cents'],400);self.assertIn('4.00 EUR',self.pending()[0]['message'])
    def test_price_increase_downgrade(self):
        self.setup_new();self.sync();self.next_cycle('8');self.assertEqual(self.sync()['updated'],1);self.assertEqual(self.pending()[0]['category'],'interesting');self.assertEqual(self.pending()[0]['current_total_cents'],900)
    def test_no_review(self):
        self.setup_new();self.sync();self.next_cycle(review=False);self.assertEqual(self.sync()['cancelled'],1);self.assertEqual(self.send()['results'],[])
    def test_missing_listing(self):
        self.setup_new();self.sync();self.run_new(f.capture(),{});self.assertEqual(self.sync()['cancelled'],1)
    def test_unprofitable(self):
        self.setup_new();self.sync();self.next_cycle('19');self.assertEqual(self.sync()['cancelled'],1)
    def test_changed_identity(self):
        self.setup_new();self.sync();self.decision=copy.deepcopy(self.decision);h=old.head(self.j);row=h[0]['snapshot']['rows'][0];rank=panel.ranking(h[1])[0];i=self.pending()[0];rank['valuation']['coverage']['lot_sha256']='a'*64
        j=d.candidate(row,rank,h[1],h[2],f.NOW,self.ctx,h[0]);self.assertNotEqual(i['model_binding'],j['model_binding']);self.assertTrue(d.blocked(j,self.hist()))
class V432(Base):
    def test_idempotent(self):
        self.setup_new();self.assertEqual(self.sync()['added'],1);self.assertEqual(self.sync()['kept'],1);self.assertEqual(len(self.hist()),1)
    def test_history(self):
        self.setup_new();self.sync();self.next_cycle('3');self.sync();self.assertEqual(sorted(r['state'] for r in self.hist()),['pending','superseded'])
    def test_accepted_no_duplicate(self):
        self.setup_new();self.sync();self.send();self.next_cycle();self.assertEqual(self.sync()['added'],0);self.assertEqual(self.send()['results'],[])
    def test_accepted_lower_price(self):
        self.setup_new();self.sync();self.send();self.next_cycle('3');self.assertEqual(self.sync()['added'],1);self.assertEqual(self.send()['results'][0]['state'],'simulated_accepted');self.assertEqual(len([r for r in self.hist() if r['state']=='accepted']),2)
    def test_unknown_blocks_new_price(self):
        self.setup_new();self.sync();
        with patch.object(old,'simulate_transport',side_effect=RuntimeError('test')):self.assertEqual(self.send()['results'][0]['state'],'simulated_unknown')
        self.next_cycle('3');self.assertEqual(self.sync()['added'],0);self.assertEqual(self.send()['results'],[])
    def test_tamper(self):
        self.setup_new();self.sync();
        with closing(sqlite3.connect(self.new)) as db,db:db.execute("UPDATE events SET payload=?",(b'{}',))
        self.assertRaises(ValueError,self.sync)
class V433(Base):
    def test_no_network(self):
        self.setup_new();self.sync();
        with patch('urllib.request.build_opener',side_effect=AssertionError('No network')):z=self.send()
        self.assertEqual(z['results'][0]['state'],'simulated_accepted');self.assertFalse(z['notifications_sent']);self.assertFalse(z['physical_delivery_verified'])
    def test_stale_after_claim(self):
        self.setup_new();self.sync();times=iter([f.NOW,'2026-12-11T09:03:00Z'])
        with patch.object(old,'simulate_transport') as m:self.assertEqual(self.send(clock=lambda:next(times))['results'][0]['state'],'simulated_pending');m.assert_not_called()
        self.assertEqual(len(self.pending()),1)
    def test_uncertain_claim(self):
        self.setup_new();self.sync();times=iter([f.NOW,'2026-12-11T08:59:59Z']);self.assertRaises(ValueError,self.send,clock=lambda:next(times));self.next_cycle('3');self.assertEqual(self.send()['results'],[]);self.assertEqual(self.hist()[0]['state'],'sending')
    def test_auction(self):
        now=self.auction(True);self.init_new(now);self.assertEqual(self.sync(now)['added'],1);self.assertEqual(self.pending()[0]['sound'],'magic');self.assertEqual(self.send(now)['results'][0]['state'],'simulated_accepted')
    def test_partial_collection(self):
        snap,b,now=c.fixture();rank=c.o.search(snap,c.P,{f.ID:b},now,s.C)['ranked_partial'][0];row=snap['rows'][0];i=d.candidate(row,dict(rank,kind='auction',partial=True),dict(as_of=now), 'a'*64,now,d.policy_context(self.db,s.C,s.P,c.P,dict(self.policy,urgent_seconds=3600),5000),dict(snapshot=snap));self.assertEqual(i['category'],'interesting');self.assertEqual(i['quantity'],3)
class V434(Base):
    def test_cli(self):
        self.setup_new();p=Path(self.tmp.name)/'context.json';p.write_text(json.dumps(self.ctx));r=subprocess.run([sys.executable,'-B','-m','jarvis_hw.market_delivery_v434','reconcile','--queue',str(self.new),'--journal',str(self.j),'--context',str(p),'--now',f.NOW],capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['added'],1)
    def test_no_implicit_historical_import(self):
        self.setup_new();self.next_cycle();self.assertEqual(self.sync()['added'],0)

class Limits(Base):
    def test_urgency_crosses_after_claim(self):
        self.policy['urgent_seconds']=590;now=self.auction();self.init_new(now);self.sync(now)
        self.assertEqual(self.pending()[0]['category'],'exceptional')
        later='2026-12-11T09:00:11+01:00';times=iter([now,later])
        with patch.object(old,'simulate_transport') as m:
            self.assertEqual(self.send(now,clock=lambda:next(times))['results'][0]['state'],'simulated_superseded');m.assert_not_called()
        self.assertEqual(self.pending()[0]['category'],'urgent');self.assertEqual(self.send(later)['results'][0]['state'],'simulated_accepted')
    def test_budget_across_dispatch_calls(self):
        from test_v365_369 import ID2
        from jarvis_hw import review_monitor_v384 as review
        first=self.pair('8','8',f.OLD);self.reg(first);review.register(self.registry,first,ID2,self.d,self.decision,f.NOW,listing_confirmed=True)
        def conf(cap):return dict(self.confirm(cap),**self.confirm(cap,id=ID2))
        self.run_new(first,conf(first));mid=self.pair('4','5','2026-12-11T08:58:30Z');self.run_new(mid,conf(mid));self.init_new();self.sync();self.assertEqual(len(self.pending()),1)
        last=self.pair('4','5');self.run_new(last,conf(last));self.sync();self.assertEqual(len(self.pending()),2)
        self.assertEqual(len(self.send()['results']),1);self.assertEqual(self.send()['results'],[]);self.assertEqual(len(self.pending()),1)
    def test_stale_reservation_can_refresh(self):
        self.setup_new();self.sync();times=iter([f.NOW,'2026-12-11T09:01:01Z']);self.assertEqual(self.send(clock=lambda:next(times))['results'][0]['state'],'simulated_pending')
        cap=market.intake(json.dumps({'itemSummaries':[f.item()]}).encode(),'2026-12-11T09:01:02Z','2026-12-11T09:01:03Z','synthetic_fixture','same query page DE')
        now='2026-12-11T09:01:03Z';from jarvis_hw import revaluation_v389 as r
        r.cycle(self.registry,self.j,self.db,cap,self.confirm(cap,now=now),now,s.C,s.P,c.P,self.policy,5000,mode='simulation')
        self.assertEqual(self.sync(now)['updated'],1);self.assertEqual(self.send(now)['results'][0]['state'],'simulated_accepted')
    def test_claim_changed_before_transport(self):
        self.setup_new();self.sync();n=0
        def clock():
            nonlocal n;n+=1
            if n==2:
                with closing(sqlite3.connect(self.new)) as db,db:db.execute("UPDATE events SET reason='changed'")
            return f.NOW
        with patch.object(old,'simulate_transport') as m:self.assertRaises(ValueError,self.send,clock=clock);m.assert_not_called()
    def test_invalid_budget_count(self):
        self.setup_new();self.ctx['alarm_policy']['max_per_cycle']=0;self.assertRaises(ValueError,self.send)
