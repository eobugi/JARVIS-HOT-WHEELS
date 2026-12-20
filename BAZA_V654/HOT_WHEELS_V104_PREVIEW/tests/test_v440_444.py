import unittest,tempfile,ssl,io,hashlib
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from jarvis_hw import trust_v435 as trust,pushover_v127 as p,alarm_trial_cli_v219 as cli,desk_v444 as desk
from jarvis_hw.body_v438 import features
from jarvis_hw.catalog_visual_v439 import rank,index
from jarvis_hw.scale_v441 import detect

def car(color='red',bg='white',stripe=False):
    im=Image.new('RGB',(100,40),bg)
    d=ImageDraw.Draw(im)
    d.rectangle((8,15,93,33),fill=color)
    d.rectangle((30,5,60,22),fill=color)
    if stripe:d.rectangle((12,20,90,24),fill='yellow')
    return im

def cards(n):
    im=Image.new('RGB',(200*n,200),'gray')
    for x in range(10,200*n,200):
        d=ImageDraw.Draw(im)
        d.rectangle((x,10,x+170,185),fill='white')
        d.rectangle((x,10,x+170,86),fill='#0066ee')
        im.paste(car().resize((166,68)),(x+2,100))
    return im

def ref(name,im,fmt='PNG'):
    data=io.BytesIO()
    im.save(data,fmt)
    raw=data.getvalue()
    return dict(image=raw,variant=name,source='synthetic',sha256=hashlib.sha256(raw).hexdigest(),reviewed=True)

class Check(unittest.TestCase):
    def setUp(self):
        self.a=ref('red',car())
        self.b=ref('green',car('green'))
    def test_tls(self):
        ctx=trust.context()
        self.assertTrue(ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED)
    def test_bad_ca(self):
        with patch.dict(trust.os.environ,{},clear=True),patch.object(trust.sys,'platform','darwin'),patch.object(trust.subprocess,'check_output',return_value=b'bad pem'):
            self.assertRaises(ssl.SSLError,trust.context)
    def test_uuid(self):
        k='12345678-aaaa-bbbb-cccc-123456789abc'
        self.assertTrue(p.valid_provider_id(k,'normal'))
        self.assertFalse(p.valid_provider_id(k,'urgent'))
    def test_trial(self):
        h='0'*64
        env=dict(JARVIS_PUSHOVER_TOKEN='A'*30,JARVIS_PUSHOVER_USER='B'*30,JARVIS_PUSHOVER_DEVICE='iphone')
        with tempfile.TemporaryDirectory() as d:
            args=(Path(d)/'trial.sqlite',h,'simulation')
            cli.ledger.create(*args)
            calls=[]
            def fake(*a,**k):
                calls.append(k['sound'])
                return dict(state='accepted',provider_id='R'*30)
            for pr in ('normal','urgent'):
                cli.sender.run(*args,pr,authorized=True,transport=fake,env=env)
                cli.observer.observe(*args,pr,seen=True,heard=True,locked=True,ack=pr=='urgent',confirmed=True)
            def poll(n,stamp):
                return cli.observer.poll(*args,f'2026-01-01T00:00:{n:02}Z',authorized=True,env=env,
                    lookup=lambda receipt,**k:dict(state='pending',receipt=receipt,last_delivered_at=stamp))
            self.assertEqual(poll(0,50)['delivery_change'],'unverified')
            self.assertEqual(poll(2,51)['state'],'throttled')
            self.assertEqual(poll(5,80)['delivery_change'],'later')
            self.assertEqual(poll(10,79)['delivery_change'],'inconsistent')
            self.assertEqual(poll(15,80)['delivery_change'],'unchanged')
            self.assertEqual(calls,['incoming',None])
    def test_scale(self):
        for n in (1,2,3):
            with self.subTest(n=n):self.assertEqual(len(detect(cards(n))['boxes']),n)
    def test_blank(self):self.assertFalse(detect(car())['boxes'])
    def test_white(self):self.assertGreater(features(car('white','#cccccc'))['color'][14],.7)
    def test_empty(self):self.assertIsNone(features(car('white')))
    def test_stripe(self):self.assertNotEqual(features(car())['decals'],features(car(stripe=True))['decals'])
    def test_pixels(self):self.assertRaises(ValueError,index,[self.a,ref('copy',car(),'BMP')])
    def test_leak(self):self.assertRaises(ValueError,index,[dict(self.a,parent_sha256='abc')],'abc')
    def test_hash(self):self.assertRaises(ValueError,index,[dict(self.a,sha256='bad')])
    def test_unverified(self):self.assertEqual(rank(car(),index([dict(self.a,reviewed=False),self.b]))['state'],'uncertain')
    def test_ocr(self):
        r=rank(car(),index([self.a,self.b]),'green')
        self.assertEqual(r['candidates'][0]['variant'],'red')
        self.assertFalse(r['valuation_allowed'])
    def test_wrong_photo(self):self.assertRaises(ValueError,desk.build,b'',dict(photo_sha256='bad'),[])
    def test_panel(self):
        photo=ref('cards',cards(2))
        d=dict(photo_sha256=photo['sha256'],rows=[dict(observations=[dict(text='<script>',confidence=.9,box=[.1,.2,.3,.4])])])
        r,page=desk.build(photo['image'],d,[self.a,self.b])
        self.assertNotIn('<script>',page)
        self.assertIn('&lt;script&gt;',page)
        self.assertEqual(sum(bool(x['text']) for x in r['rows']),1)
