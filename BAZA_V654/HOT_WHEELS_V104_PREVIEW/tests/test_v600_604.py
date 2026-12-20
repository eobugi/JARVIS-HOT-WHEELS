import unittest
from jarvis_hw.calibration_v600 import audit_splits,select_threshold,error_summary,run_trial

def row(i,truth='A',pred='A',s=.9,group='cal',ready=True):
    return dict(id=str(i),collection_id=group,source_sha256=f'{i:064x}',truth=truth,result=dict(candidates=[dict(variant=pred,combined=s)],quality_review_ready=ready))
class Calibration604(unittest.TestCase):
    def setUp(self):
        self.cal=[row(1),row(2,None,s=.4),row(3,'B',s=.6)]
        self.hold=[row(4,group='hold'),row(5,None,s=.95,group='hold')]
    def test_select(self): self.assertEqual(select_threshold(self.cal,[.5,.8])['selected']['threshold'],.8)
    def test_no_unknown(self): self.assertIsNone(select_threshold([row(1)],[.8])['selected'])
    def test_no_eligible(self): self.assertIsNone(select_threshold(self.cal,[1])['selected'])
    def test_policy(self):
        with self.assertRaises(ValueError): select_threshold(self.cal,[.8],min_accepted=True)
    def test_source_overlap(self):
        self.hold[0]['source_sha256']=self.cal[0]['source_sha256']
        with self.assertRaises(ValueError): audit_splits(self.cal,self.hold)
    def test_group_overlap(self):
        self.hold[0]['collection_id']='cal'
        with self.assertRaises(ValueError): audit_splits(self.cal,self.hold)
    def test_invalid_hash(self):
        self.hold[0]['source_sha256']='bad'
        with self.assertRaises(ValueError): audit_splits(self.cal,self.hold)
    def test_trial(self):
        r=run_trial(self.cal,self.hold,[.5,.8]); self.assertEqual(r['holdout']['wrong_unknown'],1); self.assertEqual(r['holdout']['threshold'],.8); self.assertFalse(r['calibrated']); self.assertFalse(r['audit']['independence_verified'])
    def test_no_reselect(self): self.assertIsNone(run_trial(self.cal,self.hold,[1])['holdout'])
    def test_error_summary(self): self.assertEqual(error_summary(self.hold,.8)['confusions'],[dict(truth=None,predicted='A',count=1)])
    def test_reasons(self): self.assertEqual(error_summary(self.cal,.8)['withheld_reasons']['below_threshold'],2)
