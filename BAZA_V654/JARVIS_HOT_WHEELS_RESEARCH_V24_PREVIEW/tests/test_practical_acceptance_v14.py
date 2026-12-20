import unittest,tempfile
from pathlib import Path
from app import practical_acceptance as p
from app.research_workbench import manifest
from unittest.mock import patch

class PracticalAcceptance(unittest.TestCase):
    def test_real_group_photos(self):
        r=p.group_checks(p.ROOT);self.assertEqual([x['proposed_regions'] for x in r],[8,7]);self.assertTrue(all(x['ok'] for x in r));self.assertTrue(all(not x['physical_count_confirmed'] and x['ocr_status']=='not_run' for x in r))
    def test_simulation_explicit(self):
        def fake(uploads):return [dict(observation=x,text='',reason='synthetic') for x in manifest(uploads)]
        r=p.group_checks(p.ROOT,recognize=fake);self.assertTrue(all(x['ocr_status']=='simulated' and x['recognized_candidates']==0 for x in r))
    def test_market(self):
        r=p.market_check(p.ROOT);self.assertTrue(r['ok']);self.assertEqual(r['mean_eur'],'4.53');self.assertFalse(r['approved_for_pricing'])
    def test_missing(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertFalse(p.market_check(Path(t))['ok']);self.assertTrue(all(not x['ok'] for x in p.group_checks(Path(t))))
    def test_ocr_pending(self):
        with patch.object(p.sys,'platform','linux'):
            r=p.run();self.assertTrue(r['local_checks_ok']);self.assertFalse(r['ok']);self.assertFalse(r['native_ocr_completed']);self.assertFalse(r['native_ocr_accuracy_verified'])
    def test_offline(self):
        r=p.run(request_native=False);self.assertTrue(r['ok'],r);self.assertFalse(r['live_ebay_tested']);self.assertFalse(r['native_ocr_completed'])
