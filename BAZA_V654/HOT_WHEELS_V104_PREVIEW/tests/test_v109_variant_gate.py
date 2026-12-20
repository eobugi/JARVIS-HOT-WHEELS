import unittest
from jarvis_hw.variant_gate_v109 import triage
from jarvis_hw.evidence import FLAGS
class VariantGateTest(unittest.TestCase):
    def ref(self,code='ABC12',color='red',casting='Alpha Thunder'):
        return dict(casting=casting,code=code,source='https://example.test/a',series='Race Team',series_no='1/5',color=color,year='2020')
    def report(self,text='ABC12',confidence=.9,extra=False,scope=False):
        cs=[dict(name='Alpha Thunder')]+([dict(name='Beta Racer')] if extra else [])
        return dict(schema='jarvis-candidate-audit-v1',source_sha256='a'*64,rows=[dict(id='L1',status='scope_review' if scope else 'weak_evidence',candidates=cs,excluded_scope=[],observations=[dict(id='O1',confidence=confidence,text=text)])],**FLAGS)
    def level(self,report,refs):return triage(report,refs,'b'*64)['rows'][0]['options'][0]['evidence_level']
    def test_exact_review(self):
        a=triage(self.report(),[self.ref()],'b'*64);self.assertEqual(a['rows'][0]['options'][0]['evidence_level'],'exact_code_clue_review_required');self.assertFalse(a['automatic_selection']);self.assertFalse(a['variant_confirmed'])
    def test_collision(self):self.assertEqual(self.level(self.report(),[self.ref(),self.ref(color='blue')]),'conflicting_evidence')
    def test_other_casting(self):self.assertEqual(self.level(self.report(),[self.ref(),self.ref(casting='Beta Racer')]),'conflicting_evidence')
    def test_ambiguous_name(self):self.assertEqual(self.level(self.report(extra=True),[self.ref()]),'casting_ambiguous')
    def test_series_only(self):self.assertEqual(self.level(self.report('Race Team 1/5'),[self.ref()]),'partial_text_clue_only')
    def test_low_confidence(self):self.assertEqual(self.level(self.report(confidence=.6),[self.ref()]),'partial_text_clue_only')
    def test_scope(self):self.assertEqual(self.level(self.report(scope=True),[self.ref()]),'conflicting_evidence')
    def test_conflicting_code(self):self.assertEqual(self.level(self.report('ABC12 DEF34'),[self.ref(),self.ref('DEF34')]),'conflicting_evidence')
