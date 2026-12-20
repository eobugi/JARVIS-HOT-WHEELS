import unittest
from jarvis_hw.calibration_v595 import evaluate,sweep,compare_splits

def case(i,truth='A',variant='A',s=.8,ready=True,group='g'):
    return dict(id=str(i),collection_id=group,truth=truth,result=dict(candidates=[dict(variant=variant,combined=s)],quality_review_ready=ready))
class Calibration(unittest.TestCase):
    def test_correct(self): self.assertEqual(evaluate([case(1)],.8)['precision'],1)
    def test_unknown(self): self.assertEqual(evaluate([case(1,None)],.5)['wrong_unknown'],1)
    def test_wrong_known(self): self.assertEqual(evaluate([case(1,'B')],.5)['wrong_known'],1)
    def test_threshold(self): self.assertEqual(evaluate([case(1)],.9)['withheld_correct'],1)
    def test_gate(self): self.assertEqual(evaluate([case(1,ready=False)],0)['accepted'],0)
    def test_nan(self): self.assertEqual(evaluate([case(1,s=float('nan'))],0)['reasons']['invalid_score'],1)
    def test_empty(self): self.assertIsNone(evaluate([],0)['precision'])
    def test_duplicates(self):
        with self.assertRaises(ValueError): evaluate([case(1),case(1)],0)
    def test_sweep(self): self.assertEqual([x['accepted'] for x in sweep([case(1)],[.9,.5])],[1,0])
    def test_overlap(self):
        with self.assertRaises(ValueError): compare_splits([case(1)],[case(2)],[.5])
    def test_split(self): self.assertFalse(compare_splits([case(1)],[case(2,group='h')],[.5])['holdout_evaluated'])
    def test_invalid_threshold(self):
        with self.assertRaises(ValueError): evaluate([],True)
