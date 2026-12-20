import os,sqlite3,shutil,unittest
from contextlib import closing
from jarvis_hw import durable_schedule_v143 as schedule, capture_audit_v148 as audit, one_shot_v137 as one, ebay_browse_v128 as ebay, pushover_v127 as push
from test_v145_149 import Temp,NOW,T1,result
from test_v135_139 import evidence,PROFILE
from jarvis_hw import alarm_permit_v136 as permit
from test_v125_129 import ENV
import test_v125_129 as previous

class Base(Temp):
    def mutate(self,sql,args=()):
        with closing(sqlite3.connect(self.dir/'schedule.sqlite')) as db,db:db.execute(sql,args)
    def swap(self,p):
        other=p.with_name('replacement');shutil.copy2(p,other);os.replace(other,p)
class V300(Base):
    def direct(self,read):return schedule.tick(self.dir/'schedule.sqlite',self.cfg,NOW,read=read,authorized=True)
    def test_changed_at(self):
        self.start()
        def read(q):self.mutate('UPDATE reads SET at=?',(T1,));return {'state':'received'}
        with self.assertRaises(ValueError):self.direct(read)
    def test_changed_config(self):
        self.start()
        def read(q):self.mutate('UPDATE schedule SET config=?',('different',));return {'state':'received'}
        with self.assertRaises(ValueError):self.direct(read)
    def test_replaced_db(self):
        self.start()
        def read(q):self.swap(self.dir/'schedule.sqlite');return {'state':'received'}
        with self.assertRaises(ValueError):self.direct(read)
    def test_stop_active(self):
        self.start()
        def read(q):schedule.stop(self.dir/'schedule.sqlite');return {'state':'received'}
        self.assertEqual(self.direct(read),'received');self.assertEqual(self.direct(lambda q:self.fail('read')),'stopped')
class V301(Base):
    def test_mutated_reservation_no_capture(self):
        self.start()
        def capture(q):self.mutate('UPDATE reads SET at=?',(T1,));return result()
        with self.assertRaises(ValueError):self.tick(capture=capture)
        self.assertEqual(list((self.dir/'captures').iterdir()),[])
    def test_replaced_db_no_capture(self):
        self.start()
        def capture(q):self.swap(self.dir/'schedule.sqlite');return result()
        with self.assertRaises(ValueError):self.tick(capture=capture)
        self.assertEqual(list((self.dir/'captures').iterdir()),[])
    def test_previous_capture_tamper(self):
        self.start();self.tick()
        def capture(q):(self.dir/'captures'/'0001.json').write_text('{}');return result(T1)
        self.assertEqual(self.tick(T1,capture=capture)['state'],'unavailable');self.assertFalse((self.dir/'captures'/'0002.json').exists())
    def test_invalid_result(self):
        self.start();self.assertEqual(self.tick(capture=lambda q:[])['state'],'unavailable')
class V302(Base):
    def send(self,transport):
        ev=evidence();p=permit.preview(ev,PROFILE,NOW)
        return one.deliver(self.dir/'ledger',p,ev,PROFILE,'SEND '+p['approval_code'],clock=lambda:NOW,authorized=True,transport=transport)
    def test_replace_after_send(self):
        def transport(*a,**k):self.swap(self.dir/'ledger');return {'state':'accepted','provider_id':'abc'}
        with self.assertRaises(ValueError):self.send(transport)
        self.assertEqual(self.send(lambda *a,**k:self.fail('retry'))['state'],'duplicate_blocked')
    def test_claim_mutation(self):
        def transport(*a,**k):
            with closing(sqlite3.connect(self.dir/'ledger')) as db,db:db.execute('UPDATE attempts SET approval=?',('a'*64,))
            return {'state':'accepted','provider_id':'abc'}
        with self.assertRaises(ValueError):self.send(transport)
    def test_claim_mutation_before_send(self):
        ev=evidence();p=permit.preview(ev,PROFILE,NOW);calls=0
        def clock():
            nonlocal calls
            calls+=1
            if calls==2:
                with closing(sqlite3.connect(self.dir/'ledger')) as db,db:db.execute('UPDATE attempts SET approval=?',('a'*64,))
            return NOW
        with self.assertRaises(ValueError):one.deliver(self.dir/'ledger',p,ev,PROFILE,'SEND '+p['approval_code'],clock=clock,authorized=True,transport=lambda *a,**k:self.fail('send'))
    def test_ack_in_send_reply(self):
        self.assertEqual(self.send(lambda *a,**k:{'state':'accepted','provider_id':'abc','acknowledged':True})['state'],'unknown')
class V303(unittest.TestCase):
    def test_bad_tokens(self):
        for token in (1,'a b','a\x00b','ä','a\t'):
            with self.subTest(token=token),self.assertRaises(ValueError):ebay.probe('Hot Wheels',authorized=True,env={'JARVIS_EBAY_ACCESS_TOKEN':token},request=lambda r:self.fail('network'))
    def test_bad_queries(self):
        for q in (' ','a\x00b','a\n','\ud800'):
            with self.subTest(q=repr(q)),self.assertRaises(ValueError):ebay.probe(q,authorized=True,env=ENV,request=lambda r:self.fail('network'))
    def test_non_ascii_id(self):self.assertEqual(ebay.parse({'itemSummaries':[dict(previous.V128.item,itemId='v1|１２３４５６７８９０１２|0')]})['rows'],[])
    def test_non_ascii_money(self):self.assertIsNone(ebay.money({'currency':'EUR','value':'１２.００'}))
class V304(unittest.TestCase):
    def call(self,validation,response):
        calls=[]
        def req(r):calls.append(r.full_url);return 200,validation if r.full_url==push.VALIDATE else response,{}
        return push.send('TEST','normal',authorized=True,env=ENV,request=req),calls
    def test_contradictory_validation(self):
        r,c=self.call(b'{"status":1,"devices":["testiphone"],"errors":["bad"]}',b'{}');self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
    def test_contradictory_send(self):
        r,c=self.call(b'{"status":1,"devices":["testiphone"]}',b'{"status":1,"request":"abc","errors":["bad"]}');self.assertEqual(r['state'],'unknown');self.assertEqual(len(c),2)
    def test_contradictory_receipt(self):
        self.assertEqual(push.receipt_status('r'*30,authorized=True,env=ENV,request=lambda r:(200,b'{"status":1,"acknowledged":1,"expired":0,"errors":["bad"]}',{})),{'state':'unknown'})
    def test_empty_errors(self):
        r,c=self.call(b'{"status":1,"devices":["testiphone"],"errors":[]}',b'{"status":1,"request":"abc","errors":[]}');self.assertEqual(r['state'],'accepted');self.assertEqual(len(c),2)
