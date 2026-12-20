import json,unittest,copy,io,os,re,shutil
from pathlib import Path
from PIL import Image
from jarvis_hw import annotation,dataset,benchmark,review_screen,lot_handoff,bridge
from jarvis_hw.workflow import digest,execute
from test_next_series import Fixture,CAT,ROOT,LEGACY,image

def reference(blob,kind='synthetic',rows=None):
    with Image.open(io.BytesIO(blob)) as im:w,h=im.size
    return dict(schema=annotation.SCHEMA,source_sha256=digest(blob),width=w,height=h,kind=kind,region_kind='package_reference',reviewer_note='Synthetic fixture',complete_review=True,regions=rows if rows is not None else [{'id':'R1','box':[30/300,20/300,111/300,181/300],'expected':'Porsche 911 Carrera RS 2.7'}])

class BrowserFixture(Fixture):
    def browser(self):
        try:from playwright.sync_api import sync_playwright
        except ImportError:self.skipTest('Playwright not available; no installation attempted')
        pw=sync_playwright().start();self.addCleanup(pw.stop)
        executable=os.environ.get('JARVIS_CHROMIUM') or shutil.which('chromium')
        if not executable:self.skipTest('Chromium not available')
        b=pw.chromium.launch(executable_path=executable,headless=True,args=['--no-sandbox']);self.addCleanup(b.close);return b.new_page(accept_downloads=True)
    def page(self,content):
        p=self.root/'review_ui.html';annotation.write_html(p,content);page=self.browser();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_content(content);return page,errors
    def download(self,page,button):
        with page.expect_download() as info:page.locator(button).click()
        dest=self.root/'download.json';info.value.save_as(dest);return json.loads(dest.read_bytes())

class V37(BrowserFixture):
    def test_blind_page(self):
        p=annotation.make_page(self.blob);self.assertNotIn('Porsche',p);self.assertIn('connect-src',p);self.assertIn(digest(self.blob),p)
    def test_wrong_hash(self):
        r=reference(self.blob);r['source_sha256']='a'*64
        with self.assertRaises(ValueError):annotation.validate_reference(r,self.blob)
    def test_invalid_annotation(self):
        r=reference(self.blob);r['complete_review']=False
        with self.assertRaises(ValueError):annotation.validate_reference(r,self.blob)
    def test_empty_valid(self):self.assertEqual(annotation.validate_reference(reference(self.blob,rows=[]),self.blob)['regions'],[])
    def test_browser_draw_export(self):
        page,errors=self.page(annotation.make_page(self.blob));page.locator('#export').wait_for();page.wait_for_function('!document.querySelector("#export").disabled');b=page.locator('canvas').bounding_box();page.mouse.move(b['x']+30,b['y']+20);page.mouse.down();page.mouse.move(b['x']+110,b['y']+180);page.mouse.up();page.locator('#rows input').fill('Porsche 911 Carrera RS 2.7');page.locator('#kind').select_option('synthetic');page.locator('#note').fill('Browser fixture');page.locator('#complete').check();r=self.download(page,'#export');self.assertEqual(annotation.validate_reference(r,self.blob)['regions'][0]['expected'],'Porsche 911 Carrera RS 2.7');self.assertFalse(errors)
    def test_safe_json(self):self.assertNotIn('</script>',annotation.safe_json({'text':'</script><img src=x>'}))

class RegistryFixture(Fixture):
    def register(self,kind='synthetic',rows=None):
        self.ref=self.root/'ref.json';self.ref.write_text(json.dumps(reference(self.blob,kind,rows)));return dataset.build([dict(scan=str(self.saved),reference=str(self.ref))],set())

class V38(RegistryFixture):
    def test_verify(self):r=self.register();self.assertEqual(dataset.verify(r),r)
    def test_duplicate(self):
        r=self.register();e={k:r['entries'][0][k] for k in ('scan','reference')}
        with self.assertRaises(ValueError):dataset.build([e,e],set())
    def test_known_development(self):
        r=self.register('independent_unverified');e={k:r['entries'][0][k] for k in ('scan','reference')}
        with self.assertRaises(ValueError):dataset.build([e],{digest(self.blob)})
    def test_changed_ref(self):
        r=self.register();self.ref.write_text(json.dumps(reference(self.blob,rows=[])))
        with self.assertRaises(ValueError):dataset.verify(r)
    def test_history(self):
        known=dataset.known_project_hashes(ROOT/'TEST78_TEKST/reference.json',ROOT/'RAPORTY_M1/V26_REPLAY_FRAGMENT.txt');self.assertEqual(len(known),5);self.assertIn('3f11ce83169a38081d0b6bb6e63e1702ac03e400d7ee316042ec62c6889a5ac8',known)

class V39(RegistryFixture):
    def test_benchmark(self):
        r=benchmark.run(self.register(),CAT);s=r['summary_by_kind']['synthetic'];self.assertEqual(s['localization']['matched'],1);self.assertEqual(s['reference_box_names']['correct'],1);self.assertEqual(s['end_to_end_names']['correct'],1);self.assertFalse(r['native_ocr_executed']);self.assertFalse(r['independence_verified'])
    def test_missed_reference(self):
        r=benchmark.run(self.register(rows=[{'id':'R1','box':[.6,.6,.9,.9],'expected':'Porsche 911 Carrera RS 2.7'}]),CAT)['summary_by_kind']['synthetic'];self.assertEqual(r['localization']['matched'],0);self.assertEqual(r['end_to_end_names']['recall'],0);self.assertEqual(r['unmatched_name_proposals'],1)
    def test_unknown(self):
        r=benchmark.run(self.register(rows=[{'id':'R1','box':[.1,.05,.4,.7],'expected':None}]),CAT)['summary_by_kind']['synthetic'];self.assertIsNone(r['end_to_end_names']['recall']);self.assertEqual(r['end_to_end_names']['unknown'],1)
    def test_empty(self):
        r=benchmark.run(self.register(rows=[]),CAT)['summary_by_kind']['synthetic'];self.assertEqual(r['localization']['reference'],0);self.assertIsNone(r['localization']['recall']);self.assertEqual(r['unmatched_name_proposals'],1)

class V40(BrowserFixture):
    def test_browser_review_to_legacy(self):
        r=self.legacy_report();page,errors=self.page(review_screen.build(self.saved,r));page.locator('select').select_option('correct');page.get_by_label(re.compile('^Nazwa ')).fill('Porsche 911 Carrera RS 2.7');page.get_by_label(re.compile('^Notatka ')).fill('Synthetic human review');page.locator('#checked').check();payload=self.download(page,'#export');d=self.root/'d.json';d.write_text(json.dumps(payload));out=self.root/'reviewed';bridge.export_review(self.saved,r,d,out,LEGACY,consent=True);self.assertIn('Porsche 911 Carrera RS 2.7',(out/'review.csv').read_text());self.assertFalse(errors)
    def test_locked(self):
        r=self.legacy_report();(self.saved/'review.csv').write_text('id;decision;name;note\n'+self.s['labels'][0]['id']+';accept;Porsche Carrera;checked\n');page,errors=self.page(review_screen.build(self.saved,r));self.assertEqual(page.locator('select').count(),0);self.assertIn('Zablokowane',page.locator('#rows').inner_text());self.assertFalse(errors)
    def test_no_consent(self):
        r=self.legacy_report();page,errors=self.page(review_screen.build(self.saved,r));page.locator('#export').click();self.assertIn('potwierdź',page.locator('#status').inner_text());self.assertFalse(errors)
    def test_tampered(self):
        r=self.legacy_report();(r/'report.json').write_text('{}')
        with self.assertRaises(ValueError):review_screen.build(self.saved,r)

class V41(Fixture):
    def entry(self):
        r=self.legacy_report();p=bridge.prepare(self.saved,r);d=self.root/'decision.json';d.write_text(json.dumps({**{k:p[k] for k in review_screen.KEYS},'decisions':[dict(id=p['rows'][0]['legacy_id'],decision='correct',name='Porsche 911 Carrera RS 2.7',note='Synthetic review')]}));return dict(saved=str(self.saved),replay=str(r),decisions=str(d))
    def test_real_intake(self):
        e=self.entry();out=self.root/'lot';r=lot_handoff.execute([e],1,out,consent=True);self.assertEqual((r['reviewed_names'],r['research_ready']),(1,0));lot=json.loads((out/'lot.json').read_text());self.assertEqual(lot['rows'][0]['status'],'pending');self.assertEqual(lot['rows'][0]['code'],'');self.assertFalse(r['pricing_approved']);self.assertTrue((out/'MANIFEST.sha256').is_file());self.assertIn(';pending;', (self.saved/'review.csv').read_text())
    def test_two_photos(self):
        first=self.entry();original=self.saved;self.saved=self.root/'saved2';self.saved.mkdir();self.blob=image([((30,20,110,180),'red')]);self.s['source_sha256']=digest(self.blob);self.s['labels'][0]['id']=digest(self.blob)[:16]+'-L0001'
        raw={'source.png':self.blob,'scan.json':json.dumps(self.s).encode(),'review.html':b'old'}
        for n,b in raw.items():(self.saved/n).write_bytes(b)
        (self.saved/'evidence_hashes.json').write_text(json.dumps({n:digest(b) for n,b in raw.items()}));(self.saved/'review.csv').write_text('id;decision;name;note\n'+self.s['labels'][0]['id']+';pending;;\n');(self.saved/'manual.csv').write_text('left;top;right;bottom;name;note\n')
        r=self.root/'replay2';execute(self.saved,CAT,r);p=bridge.prepare(self.saved,r);d=self.root/'decision2.json';d.write_text(json.dumps({**{k:p[k] for k in review_screen.KEYS},'decisions':[dict(id=p['rows'][0]['legacy_id'],decision='correct',name='Porsche 911 Carrera RS 2.7',note='Synthetic second review')]}));second=dict(saved=str(self.saved),replay=str(r),decisions=str(d));out=self.root/'lot'
        result=lot_handoff.execute([first,second],2,out,consent=True);self.assertEqual((result['photos'],result['reviewed_names'],result['research_ready']),(2,2,0));self.assertIn(';pending;', (original/'review.csv').read_text());self.assertIn(';pending;', (self.saved/'review.csv').read_text())
    def test_duplicate(self):
        e=self.entry();out=self.root/'lot' 
        with self.assertRaises(ValueError):lot_handoff.execute([e,e],2,out,consent=True)
        self.assertFalse(out.exists())
    def test_no_consent(self):
        e=self.entry()
        with self.assertRaises(ValueError):lot_handoff.execute([e],1,self.root/'lot')
    def test_atomic_failure(self):
        e=self.entry();Path(e['decisions']).write_text('{}');out=self.root/'lot'
        with self.assertRaises(ValueError):lot_handoff.execute([e],1,out,consent=True)
        self.assertFalse(out.exists());self.assertFalse(list(self.root.glob('.jarvis-v41-*')))
    def test_existing(self):
        e=self.entry();out=self.root/'lot';out.mkdir();(out/'keep').write_text('original')
        with self.assertRaises(FileExistsError):lot_handoff.execute([e],1,out,consent=True)
        self.assertEqual((out/'keep').read_text(),'original')
if __name__=='__main__':unittest.main()
