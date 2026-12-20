import copy, sqlite3, json
from contextlib import closing
from jarvis_hw import revaluation_v389 as r, market_panel_v359 as panel, market_monitor_v369 as mon
from test_v380_384 import Base
from test_v61 import row
import test_v350_354 as f
import test_v320_324 as s
import test_v325_329 as c

class Setup(Base):
    def run_new(self,cap,conf):
        return r.cycle(self.registry,self.j,self.db,cap,conf,f.NOW,s.C,s.P,c.P,self.policy,5000,mode='simulation')
    def old(self,price='4'):
        return f.capture(f.item(price),at=f.OLD)
    def middle(self,price='4'):
        return f.capture(f.item(price),at='2026-12-11T08:58:30Z')
    def clear_sales(self):
        with closing(sqlite3.connect(self.db)) as db,db:db.execute('DELETE FROM evidence')

class V385(Setup):
    def test_sales_arrive(self):
        self.clear_sales();old=self.old();self.reg(old);a=self.run_new(old,self.confirm(old));self.assertEqual(a['proposed'],[])
        self.add();b=self.run_new(self.c,self.confirm(self.c));self.assertEqual(b['proposed'][0]['event'],'valuation_became_eligible');self.assertEqual(b['proposed'][0]['previous_valuation_state'],'needs_sold_comparisons');self.assertEqual(b['proposed'][0]['current_total_cents'],500)
    def test_no_sales(self):
        self.clear_sales();old=self.old();self.reg(old);self.run_new(old,self.confirm(old));self.assertEqual(self.run_new(self.c,self.confirm(self.c))['proposed'],[])
    def test_baseline(self):
        self.reg();self.assertEqual(self.run_new(self.c,self.confirm(self.c))['proposed'],[])
class V386(Setup):
    def test_confirm_after_unknown(self):
        old=self.old();self.run_new(old,{});self.reg();b=self.run_new(self.c,self.confirm(self.c));self.assertEqual(b['proposed'][0]['previous_valuation_state'],'needs_listing_review')
    def test_no_current_confirmation(self):
        old=self.old();self.run_new(old,{});self.reg();self.assertEqual(self.run_new(self.c,{})['proposed'],[])
    def test_new_identity_title(self):
        old=self.old();self.run_new(old,{});cap=f.capture(f.item(title='Hot Wheels changed'));self.reg(cap);self.assertEqual(self.run_new(cap,self.confirm(cap))['proposed'],[])
class V387(Setup):
    def test_higher_sales_without_tier_upgrade(self):
        self.clear_sales();self.add([row(i,item_eur='12',sold_date='2026-12-10') for i in (1,2,3)]);old=self.old();self.reg(old);a=self.run_new(old,self.confirm(old));self.assertEqual(r.tier(panel.ranking(a)[0],self.policy),'interesting')
        self.add([row(i,item_eur='25',sold_date='2026-12-11') for i in (4,5,6)])
        # Conservative minimum remains 12; adding higher prices alone must not trigger escalation.
        b=self.run_new(self.c,self.confirm(self.c));self.assertEqual(b['proposed'],[])
    def test_tier_upgrade(self):
        self.clear_sales();self.add([row(i,item_eur='12',sold_date='2026-11-25') for i in (1,2,3)]);old=self.old();self.reg(old);a=self.run_new(old,self.confirm(old));self.assertEqual(r.tier(panel.ranking(a)[0],self.policy),'interesting')
        self.add([row(i,item_eur='25',sold_date='2026-12-11') for i in (4,5,6)])
        b=self.run_new(self.c,self.confirm(self.c));self.assertEqual(b['proposed'][0]['event'],'eligibility_escalated');self.assertEqual(b['proposed'][0]['category'],'exceptional');self.assertEqual(b['proposed'][0]['previous_category'],'interesting')
    def test_tier_logic(self):
        def d(p,partial=False):return dict(partial=partial,valuation=dict(forecast=dict(profit_before_tax_eur=p)))
        self.assertIsNone(r.tier(d('0'),self.policy));self.assertEqual(r.tier(d('12'),self.policy),'exceptional');self.assertEqual(r.tier(d('12',True),self.policy),'interesting')
    def test_price_drop_precedence(self):
        old=self.old('8');self.reg(old);self.run_new(old,self.confirm(old));b=self.run_new(self.c,self.confirm(self.c));self.assertEqual(len(b['proposed']),1);self.assertEqual(b['proposed'][0]['event'],'total_price_drop')
class V388(Setup):
    def test_dedup_after_lost_review(self):
        old=self.old();self.run_new(old,{});mid=self.middle();self.reg(mid);b=self.run_new(mid,self.confirm(mid));self.assertEqual(len(b['proposed']),1)
        cap=f.capture(f.item(),at='2026-12-11T08:58:45Z');self.run_new(cap,{});z=self.run_new(self.c,self.confirm(self.c));self.assertEqual(z['proposed'],[]);self.assertEqual(len(z['suppressed']),1)
    def test_unchanged_rank_no_repeat(self):
        old=self.old();self.reg(old);self.run_new(old,self.confirm(old));self.assertEqual(self.run_new(self.c,self.confirm(self.c))['proposed'],[])
    def test_deferred_revaluation_retried(self):
        from jarvis_hw import review_monitor_v384 as review
        from test_v365_369 import ID2
        old=self.pair(at=f.OLD);self.run_new(old,{})
        mid=self.pair(at='2026-12-11T08:58:30Z');self.reg(mid)
        review.register(self.registry,mid,ID2,self.d,self.decision,f.NOW,listing_confirmed=True)
        conf=dict(self.confirm(mid),**self.confirm(mid,id=ID2));b=self.run_new(mid,conf)
        self.assertEqual(len(b['proposed']),1);self.assertEqual(len(b['deferred']),1)
        cap=self.pair();conf=dict(self.confirm(cap),**self.confirm(cap,id=ID2));z=self.run_new(cap,conf)
        self.assertEqual(len(z['proposed']),1);self.assertEqual(z['proposed'][0]['event'],'deferred_revalidated');self.assertEqual(z['proposed'][0]['id'],b['deferred'][0]['id'])
    def test_history_persisted(self):
        old=self.old();self.run_new(old,{});self.reg();z=self.run_new(self.c,self.confirm(self.c));self.assertEqual(panel.saved_report(self.j,f.CAP),z);self.assertEqual(self.count('proposals'),1)
class V389(Setup):
    def test_prior_legacy_cycle(self):
        old=self.old();self.cycle_new(old,{});self.reg();z=self.run_new(self.c,self.confirm(self.c));self.assertEqual(len(z['proposed']),1);self.assertFalse(z['notifications_sent']);self.assertFalse(z['live_network'])
    def test_rank_updated(self):
        self.clear_sales();old=self.old();self.reg(old);self.run_new(old,self.confirm(old));self.add();z=self.run_new(self.c,self.confirm(self.c));self.assertEqual(panel.ranking(z)[0]['valuation']['forecast']['profit_before_tax_eur'],'12.00');self.assertIn('NIE WYSŁANO',mon.render(z))
    def test_replay_rejected(self):
        self.reg();self.run_new(self.c,self.confirm(self.c));self.assertRaises(ValueError,self.run_new,self.c,self.confirm(self.c))
