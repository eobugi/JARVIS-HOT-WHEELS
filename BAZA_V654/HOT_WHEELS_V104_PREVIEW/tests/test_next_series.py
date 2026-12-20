import copy,hashlib,io,json,tempfile,unittest,sys
from pathlib import Path
from PIL import Image,ImageDraw
from jarvis_hw import transfer,geometry,packages,variants,bridge
from jarvis_hw.workflow import execute,digest
from jarvis_hw.evidence import FLAGS,report,manual_regions
from test_series import CAT,CATALOG,obs,scan
ROOT=CAT.parents[1];LEGACY=ROOT/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW';REFS=LEGACY/'examples/real_photos/variant_references.json'

def image(rects=(), size=(300,300),bg='white'):
    im=Image.new('RGB',size,bg);d=ImageDraw.Draw(im)
    for box,color in rects:d.rectangle(box,fill=color)
    b=io.BytesIO();im.save(b,'PNG');return b.getvalue()
class Fixture(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name);self.saved=self.root/'saved';self.saved.mkdir();self.blob=image([((30,20,110,180),'blue')]);self.s=scan([obs('Porsche 911 Carrera RS 2.7'),obs('Hot Wheels',tile='/private/path')],digest(self.blob));self.s.update(width=300,height=300,native_ocr=False,labels=[dict(id=digest(self.blob)[:16]+'-L0001',name='Porsche Carrera',box=[.1,.1,.4,.15],confirmed=False)])
        raw={'source.png':self.blob,'scan.json':json.dumps(self.s).encode(),'review.html':b'old'}
        for n,b in raw.items():(self.saved/n).write_bytes(b)
        (self.saved/'evidence_hashes.json').write_text(json.dumps({n:digest(b) for n,b in raw.items()}));(self.saved/'review.csv').write_text('id;decision;name;note\n'+self.s['labels'][0]['id']+';pending;;\n');(self.saved/'manual.csv').write_text('left;top;right;bottom;name;note\n')
    def legacy_report(self):
        r=self.root/'replay';execute(self.saved,CAT,r);return r
class V32(Fixture):
    def test_requires_consent(self):
        with self.assertRaises(ValueError):transfer.export_scan(self.saved)
    def test_minimal_and_replay(self):
        p=transfer.export_scan(self.saved,consent=True);self.assertFalse(p['photo_included']);self.assertNotIn('/private/path',str(p));self.assertNotIn('labels',p['scan']);self.assertEqual(len(p['scan']['observations']),2)
        r=transfer.replay(p,CAT)['report'];self.assertFalse(r['transfer']['photo_verified_locally']);self.assertEqual(r['rows'][0]['candidates'][0]['name'],'Porsche 911 Carrera RS 2.7')
    def test_tamper(self):
        p=transfer.export_scan(self.saved,consent=True);p['scan']['observations'][0]['text']='Ford GT40'
        with self.assertRaises(ValueError):transfer.verify_packet(p)
    def test_photo_tamper(self):
        (self.saved/'source.png').write_bytes(b'changed')
        with self.assertRaises(ValueError):transfer.export_scan(self.saved,consent=True)
    def test_exif_rotated_source(self):
        im=Image.new('RGB',(100,160),'white');exif=im.getexif();exif[274]=6;f=io.BytesIO();im.save(f,'JPEG',exif=exif);b=f.getvalue();self.s.update(width=160,height=100,source_sha256=digest(b));(self.saved/'source.png').unlink();raw={'source.jpg':b,'scan.json':json.dumps(self.s).encode(),'review.html':b'old'}
        for n,data in raw.items():(self.saved/n).write_bytes(data)
        (self.saved/'evidence_hashes.json').write_text(json.dumps({n:digest(data) for n,data in raw.items()}));p=transfer.export_scan(self.saved,consent=True);self.assertEqual((p['scan']['width'],p['scan']['height']),(160,100));self.assertEqual(execute(self.saved,CAT,self.root/'rotated')['width'],160)
    def test_no_overwrite(self):
        p=self.root/'export.json';transfer.write_new(p,{'x':1})
        with self.assertRaises(FileExistsError):transfer.write_new(p,{'x':2})
        self.assertEqual(json.loads(p.read_bytes()),{'x':1})
class V33(unittest.TestCase):
    def fixture(self):
        p={'source_sha256':'a'*64,'region_kind':'package_proposal','regions':[{'id':'p1','box':[0,0,.4,.4]},{'id':'p2','box':[0,0,.4,.4]},{'id':'p3','box':[.8,.8,1,1]}]};r={'source_sha256':'a'*64,'kind':'synthetic','region_kind':'package_reference','regions':[{'id':'a','box':[0,0,.4,.4]},{'id':'b','box':[.5,.5,.7,.7]}]};return p,r
    def test_duplicates_and_misses(self):
        p,r=self.fixture();m=geometry.evaluate_regions(p,r);self.assertEqual((m['matched'],m['precision'],m['recall']),(1,1/3,.5));self.assertFalse(m['physical_count_confirmed'])
    def test_matching_not_greedy(self):
        p,r=self.fixture();p['regions']=[{'id':'a','box':[.0,0,.6,.4]},{'id':'b','box':[0,0,.4,.4]}];r['regions']=[{'id':'r1','box':[0,0,.4,.4]},{'id':'r2','box':[.2,0,.6,.4]}];self.assertEqual(geometry.evaluate_regions(p,r)['matched'],2)
    def test_wrong_kind(self):
        p,r=self.fixture();p['region_kind']='text'
        with self.assertRaises(ValueError):geometry.evaluate_regions(p,r)
    def test_wrong_photo(self):
        p,r=self.fixture();r['source_sha256']='b'*64
        with self.assertRaises(ValueError):geometry.evaluate_regions(p,r)
    def test_empty(self):
        p,r=self.fixture();p['regions']=[];m=geometry.evaluate_regions(p,r);self.assertIsNone(m['precision']);self.assertEqual(m['recall'],0)
    def test_real_test78_text(self):
        r=geometry.historical_reference(json.loads((ROOT/'TEST78_TEKST/reference.json').read_text()));self.assertEqual((len(r),sum(len(c['regions']) for c in r),sum(x['expected'] is not None for c in r for x in c['regions'])),(4,78,72));self.assertFalse(r[0]['photo_available']);self.assertEqual(r[0]['regions'][0]['box'],[.006,.086,.183,.411])
class V34(unittest.TestCase):
    def test_two_colors(self):
        b=image([((20,30,99,179),'blue'),((160,40,239,189),'red')]);p=packages.propose(b);self.assertEqual(len(p['regions']),2);self.assertFalse(p['physical_count_confirmed']);ref={'source_sha256':digest(b),'kind':'synthetic','region_kind':'package_reference','regions':[{'id':'A','box':[20/300,30/300,100/300,180/300]},{'id':'B','box':[160/300,40/300,240/300,190/300]}]};self.assertEqual(geometry.evaluate_regions(p,ref)['recall'],1)
    def test_empty(self):self.assertEqual(packages.propose(image())['regions'],[])
    def test_touching(self):self.assertEqual(packages.propose(image([((10,20,89,169),'blue'),((90,20,169,169),'red')]))['regions'],[])
    def test_border(self):self.assertEqual(packages.propose(image([((0,20,79,169),'blue')]))['regions'],[])
    def test_background(self):
        b=image([((0,0,149,299),'black')]);self.assertEqual(packages.propose(b)['status'],'abstain_nonuniform_background')
    def test_proposals_feed_replay(self):
        b=image([((20,30,99,179),'blue'),((160,40,239,189),'red')]);p=packages.propose(b);s=scan([obs('Porsche 911 Carrera RS 2.7',(.08,.2,.3,.25)),obs('Toyota Supra',(.55,.3,.75,.35))],digest(b));s.update(width=300,height=300);g,u=manual_regions(s,packages.to_review_regions(p));r=report(CATALOG,s,g,u,'manual_regions');self.assertEqual(len(r['rows']),2);self.assertEqual([x['candidates'][0]['name'] for x in r['rows']],['Porsche 911 Carrera RS 2.7','Toyota Supra']);self.assertFalse(r['physical_count_confirmed'])
    def test_overlay(self):
        b=image([((20,30,99,179),'blue')]);p=packages.propose(b);self.assertTrue(packages.overlay(b,p).startswith(b'\x89PNG'));self.assertEqual(len(packages.to_review_regions(p)['regions']),1)
        with self.assertRaises(ValueError):packages.overlay(image(),p)
class V35(unittest.TestCase):
    def build(self,lines,name='Toyota Supra'):
        refs,h=variants.load_refs(REFS);r={'schema':'jarvis-candidate-audit-v1','source_sha256':'a'*64,**FLAGS,'rows':[{'id':'A','candidates':[{'name':name}], 'observations':[dict(obs(t),id=str(i)) for i,t in enumerate(lines)]}]};return variants.inspect(r,refs,h)['rows'][0]
    def test_real_references(self):self.assertEqual(len(variants.load_refs(REFS)[0]),26)
    def test_supra_ambiguity(self):
        row=self.build(['Toyota Supra','201/250']);opts=[o for o in row['options'] if o['reference']['code'] in ('CFH90','CFJ41')];self.assertEqual(len(opts),2);self.assertTrue(all('collector_no' in o['ocr_agreements'] and not o['confirmed'] for o in opts))
    def test_code_disambiguation(self):
        row=self.build(['Toyota Supra','CFJ41']);opts={o['reference']['code']:o for o in row['options']};self.assertIn('code',opts['CFJ41']['ocr_agreements']);self.assertIn('different_or_multiple_known_codes',opts['CFH90']['conflicts']);self.assertFalse(row['variant_confirmed'])
    def test_partial_code_not_a_match(self):
        row=self.build(['CFJ410']);self.assertFalse(row['unresolved_codes'])
    def test_unknown(self):self.assertEqual(self.build(['nonsense'],'nonexistent casting')['status'],'no_local_reference')
class V36(Fixture):
    def decision(self,r,decision='correct',name='Porsche 911 Carrera RS 2.7'):
        p=bridge.prepare(self.saved,r);self.assertEqual(p['rows'][0]['suggestions'][0],'Porsche 911 Carrera RS 2.7');x={k:p[k] for k in ('source_sha256','scan_sha256','report_sha256','review_sha256','manual_sha256')};x['decisions']=[dict(id=p['rows'][0]['legacy_id'],decision=decision,name=name,note='Synthetic human review')];d=self.root/'decision.json';d.write_text(json.dumps(x));return d
    def test_real_legacy_intake(self):
        r=self.legacy_report();d=self.decision(r);before=(self.saved/'review.csv').read_bytes();out=self.root/'new';result=bridge.export_review(self.saved,r,d,out,LEGACY,consent=True);self.assertEqual(result['updated_name_reviews'],1);self.assertEqual((self.saved/'review.csv').read_bytes(),before)
        sys.path.insert(0,str(LEGACY));from preview_v18.workflow import intake
        lot=intake([out],1);self.assertEqual(lot['rows'][0]['reviewed_name'],'Porsche 911 Carrera RS 2.7');self.assertEqual(lot['rows'][0]['status'],'pending');self.assertEqual(lot['rows'][0]['code'],'')
    def test_requires_consent(self):
        r=self.legacy_report();d=self.decision(r)
        with self.assertRaises(ValueError):bridge.export_review(self.saved,r,d,self.root/'new',LEGACY)
    def test_reject_stale_report(self):
        r=self.legacy_report();(r/'report.json').write_text('{}')
        with self.assertRaises(ValueError):bridge.prepare(self.saved,r)
    def test_invalid_accept(self):
        r=self.legacy_report();d=self.decision(r,'accept')
        with self.assertRaises(ValueError):bridge.export_review(self.saved,r,d,self.root/'new',LEGACY,consent=True)
        self.assertFalse((self.root/'new').exists())
    def test_protect_existing(self):
        r=self.legacy_report();(self.saved/'review.csv').write_text('id;decision;name;note\n'+self.s['labels'][0]['id']+';accept;Porsche Carrera;already checked\n');d=self.decision(r)
        with self.assertRaises(ValueError):bridge.export_review(self.saved,r,d,self.root/'new',LEGACY,consent=True)
    def test_stale_pending_review(self):
        r=self.legacy_report();d=self.decision(r);(self.saved/'review.csv').write_text('id;decision;name;note\n'+self.s['labels'][0]['id']+';pending;;new note\n')
        with self.assertRaisesRegex(ValueError,'changed after planning'):bridge.export_review(self.saved,r,d,self.root/'new',LEGACY,consent=True)
    def test_ambiguous_mapping(self):
        r={'rows':[{'id':'1','box':[.1,.1,.4,.15],'candidates':[{'name':'Porsche Carrera'}]},{'id':'2','box':[.1,.1,.4,.15],'candidates':[]}]};self.assertEqual(bridge.mapping(self.s,r)[0]['suggestions'],[])
if __name__=='__main__':unittest.main()
