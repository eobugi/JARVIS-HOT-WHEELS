import unittest,urllib.parse
from jarvis_hw import ebay_browse_v128 as ebay, reviewed_auction_v130 as review, browse_transport_v251 as decode, alarm_permit_v136 as permit, capture_approval_v151 as approval, pushover_v127 as push
from test_v125_129 import ENV
import test_v125_129 as previous
from test_v130_134 import sample
from test_v120_124 import NOW,PROFILE
from test_v150_154 import Setup

class V285(unittest.TestCase):
    def end(self,s):return ebay.parse({'itemSummaries':[dict(previous.V128.item,itemEndDate=s)]})['rows'][0]['ends_at']
    def test_bad_offset(self):
        for s in ('+00:60','+01:99','+24:00','+0100','+01:00:30'):
            with self.subTest(s=s):self.assertIsNone(self.end('2026-12-11T09:10:00'+s))
    def test_overflow(self):self.assertIsNone(self.end('0001-01-01T00:00:00+01:00'))
    def test_invalid_type(self):
        for s in (None,False,123,{},'2026-12-11 08:10:00Z'):
            with self.subTest(s=s):self.assertIsNone(self.end(s))
    def test_fraction_and_offset(self):self.assertEqual(self.end('2026-12-11T09:10:00.999+01:00'),'2026-12-11T08:10:00+00:00')

class V286(unittest.TestCase):
    def test_non_object(self):
        with self.assertRaises(ValueError):review._json(b'[]')
    def test_recursion(self):
        for fn in (review._json,decode.decode_response):
            with self.subTest(fn=fn),self.assertRaises(ValueError):fn(b'{"a":'+b'['*2000+b'0'+b']'*2000+b'}')
    def test_nonfinite(self):
        for raw in (b'{"total":NaN}',b'{"x":1e999}'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):review._json(raw)
    def test_bool_evidence(self):
        e=review.build(*sample());e['source_authenticated']=0
        with self.assertRaises(ValueError):review.verify(e,NOW)
    def test_float_evidence(self):
        e=review.build(*sample());e['packet']['snapshot']['rows'][0]['bid_cents']=4000.0
        with self.assertRaises(ValueError):review.verify(e,NOW)

class V287(Setup):
    def test_selection_bool(self):
        s=self.init();s['number']=True
        with self.assertRaises(ValueError):approval.prepare(self.cfg,self.dir,s,25,NOW,confirmed=True)
    def test_approval_float(self):
        p=self.approve();p['permit']['total_cents']=4500.0
        with self.assertRaises(ValueError):approval.verify(self.cfg,self.dir,p,NOW,'SEND '+p['approval_code'])
    def test_permit_float(self):
        e=review.build(*sample());p=permit.preview(e,PROFILE,NOW);p['total_cents']=4500.0
        with self.assertRaises(ValueError):permit.validate(p,e,PROFILE,NOW,'SEND '+p['approval_code'])

class V288(unittest.TestCase):
    def run_push(self,validation=b'{"status":1,"devices":["testiphone"]}',response=b'{"status":1,"request":"abc"}'):
        calls=[]
        def req(r):calls.append(r.full_url);return 200,validation if r.full_url==push.VALIDATE else response,{}
        return push.send('TEST','normal',authorized=True,env=ENV,request=req),calls
    def test_duplicate_status(self):
        r,c=self.run_push(validation=b'{"status":0,"status":1,"devices":["testiphone"]}');self.assertEqual(r['state'],'failed');self.assertEqual(c,[push.VALIDATE])
    def test_bool_status(self):
        r,c=self.run_push(validation=b'{"status":true,"devices":["testiphone"]}');self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
    def test_duplicate_device(self):
        r,c=self.run_push(validation=b'{"status":1,"devices":["testiphone","testiphone"]}');self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
    def test_invalid_provider(self):
        for response in (b'{"status":1,"request":"abc/def"}',b'{"status":1,"request":"a","request":"b"}',b'{"status":true,"request":"abc"}',None):
            with self.subTest(response=response):r,c=self.run_push(response=response);self.assertEqual(r['state'],'unknown');self.assertEqual(len(c),2)
    def test_receipt_inconsistent(self):
        for raw in (b'{"status":1,"acknowledged":1,"expired":1}',b'{"status":1,"acknowledged":true,"expired":0}',b'{"status":1,"acknowledged":1}'):
            with self.subTest(raw=raw):self.assertEqual(push.receipt_status('r'*30,authorized=True,env=ENV,request=lambda req:(200,raw,{})),{'state':'unknown'})
    def test_receipt_valid(self):
        for ack,exp,state in ((1,0,'acknowledged'),(0,1,'expired'),(0,0,'pending')):
            raw=('{'+'"status":1,"acknowledged":%s,"expired":%s}'%(ack,exp)).encode();self.assertEqual(push.receipt_status('r'*30,authorized=True,env=ENV,request=lambda req:(200,raw,{}))['state'],state)

class V289(unittest.TestCase):
    def simulate(self,remaining,times):
        calls=[];it=iter(times)
        def req(r):calls.append(r);return 200,(b'{"status":1,"devices":["testiphone"]}' if r.full_url==push.VALIDATE else b'{"status":1,"receipt":"rrrrrrrrrrrrrrrrrrrrrrrrrrrrrr"}'),{}
        return push.send('TEST','urgent',remaining=remaining,authorized=True,env=ENV,request=req,monotonic=lambda:next(it)),calls
    def test_fraction_round_up(self):
        r,c=self.simulate(60,[0,0.1]);self.assertEqual(r['state'],'accepted');self.assertEqual(urllib.parse.parse_qs(c[-1].data.decode())['expire'],['59'])
    def test_fraction_boundary(self):
        r,c=self.simulate(30,[0,0.01]);self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
    def test_invalid_start(self):
        for val in (float('nan'),float('inf'),True,None):
            r,c=self.simulate(60,[val]);self.assertEqual(r['state'],'failed');self.assertEqual(c,[])
    def test_invalid_end(self):
        r,c=self.simulate(60,[0,float('nan')]);self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
