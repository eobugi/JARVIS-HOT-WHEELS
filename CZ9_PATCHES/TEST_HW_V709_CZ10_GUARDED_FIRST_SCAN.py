"""Linux fixture tests. No physical native Vision or macOS sandbox assertions."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import HW_V709_CZ10_GUARDED_FIRST_SCAN as m

class Guard:
    def source(self,p,project):return Path(p)

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.photo=self.root/'new.jpg'
        self.photo.write_bytes(b'photo fixture')
        self.digest=m.sha(self.photo.read_bytes())
    def test_photo_integrity(self):
        self.assertEqual(m.photo_input(Guard(),self.photo,self.digest),(self.photo,b'photo fixture'))
        with self.assertRaises(m.Refusal):m.photo_input(Guard(),self.photo,'0'*64)
    def test_symlink_and_limit(self):
        link=self.root/'link.jpg';link.symlink_to(self.photo)
        with self.assertRaises(OSError):m.photo_input(Guard(),link,self.digest)
        with self.assertRaises(m.Refusal):m.read_regular(self.photo,2)
    def test_reject_old_session(self):
        p=self.root/'PREFLIGHT_CZ10_old';p.mkdir()
        f=p/'new.jpg';f.write_bytes(b'x')
        with self.assertRaises(m.Refusal):m.photo_input(Guard(),f,m.sha(b'x'))
    def test_pinned_load(self):
        p=self.root/'code.py';p.write_bytes(b'value=42')
        self.assertEqual(m.load(p,m.sha(b'value=42')).value,42)
        with self.assertRaises(m.Refusal):m.load(p,'0'*64)
    def test_vision_gate(self):
        d=self.root/m.VISION_SCRATCH;d.mkdir()
        raw=b'vision fixture';(d/'vision_native.json').write_bytes(raw)
        data=dict(status='native_vision_smoke_passed',synthetic_text='HOT WHEELS 123',development_photo_lines=36,raw_sha256=m.sha(raw),field_accuracy_measured=False)
        (d/'VISION_SMOKE_RECEIPT.json').write_text(json.dumps(data))
        with patch.object(m,'VISION_SHA',m.sha(raw)):
            self.assertEqual(m.vision_gate(self.root),m.sha(raw))
            (d/'vision_native.json').write_bytes(b'tampered')
            with self.assertRaises(m.Refusal):m.vision_gate(self.root)
    def fixture(self):
        return b"""
import tempfile,subprocess,json
from pathlib import Path
def scan(pilot,patches,pre,photo):
    session=Path(tempfile.mkdtemp(prefix='PIERWSZE_ROZPOZNANIE_V709_',dir=pilot.parent))
    r=subprocess.run(['/usr/bin/swift',str(pilot/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift'),str(photo)],check=True)
    (session/'review.html').write_text('review only')
    import hashlib
    summary=dict(source_photo_sha256=hashlib.sha256(photo.read_bytes()).hexdigest(),native_runner_completed=True,new_native_ocr=True,
    field_accuracy_measured=False,physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False,visual_reference_ranking=False,panel=str(session/'review.html'))
    (session/'complete.json').write_text(json.dumps(summary))
    return summary
"""
    def test_child_redirect_and_swift(self):
        pilot=self.root/'pilot';pilot.mkdir()
        target=self.root/'scratch';target.mkdir()
        raw=self.fixture()
        with patch.object(subprocess,'run') as swift:
            result=m.child_main(raw,m.sha(raw),self.root/'first.py',pilot,self.root,target,self.photo,self.digest)
            args=swift.call_args.args[0]
            self.assertEqual(args[:3],['/usr/bin/swift','-module-cache-path',str(target/'swift_cache')])
        self.assertEqual(Path(result['session']).parent,target)
        self.assertFalse(any(self.root.glob('PIERWSZE_ROZPOZNANIE*')))
        self.assertEqual(result['panel_sha256'],m.sha(b'review only'))
    def test_unexpected_swift_refused(self):
        target=self.root/'scratch';target.mkdir()
        raw=self.fixture().replace(b"pilot/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift'",b"pilot/'wrong.swift'")
        with patch.object(subprocess,'run') as swift:
            with self.assertRaises(m.Refusal):m.child_main(raw,m.sha(raw),self.root/'first.py',self.root/'pilot',self.root,target,self.photo,self.digest)
            swift.assert_not_called()
    def test_tampered_summary_and_acceptance(self):
        session=self.root/'session';session.mkdir()
        panel=session/'review.html';panel.write_text('review')
        summary=dict(source_photo_sha256=self.digest,native_runner_completed=True,new_native_ocr=True,
          field_accuracy_measured=False,physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False,visual_reference_ranking=False,panel=str(panel))
        (session/'complete.json').write_text(json.dumps(summary))
        self.assertEqual(m.validate_summary(summary,session,self.digest)['status'],'first_scan_child_completed')
        with self.assertRaises(m.Refusal):m.validate_summary(dict(summary,variant_confirmed=True),session,self.digest)
        with self.assertRaises(m.Refusal):m.validate_summary(dict(summary,new_field=1),session,self.digest)
    def test_child_dispatch_argument_order(self):
        compile(m.CHILD,'child','exec')
        wrapper=Path(m.__file__).read_bytes()
        # The child entrypoint is validated using a synthetic replacement child_main,
        # without calling Swift, so dispatch and exclusive receipt creation are covered.
        wrapper+=b"\ndef child_main(raw,expected,first,pilot,patches,target,photo,photo_sha):\n return dict(target=str(target),photo=str(photo),digest=photo_sha)\n"
        import base64
        target=self.root/'scratch';target.mkdir()
        args=[sys.executable,'-I','-B','-c',m.CHILD,base64.b64encode(wrapper).decode(),m.sha(wrapper),'eA==',m.sha(b'x'),str(self.root/'first'),str(self.root/'pilot'),str(self.root/'patches'),str(target),str(self.photo),self.digest]
        r=subprocess.run(args,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads((target/'FIRST_SCAN_CHILD.json').read_text()),dict(target=str(target),photo=str(self.photo),digest=self.digest))
if __name__=='__main__':unittest.main()
