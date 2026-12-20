import copy, unittest
from jarvis_hw.ranking_guard_v103 import rerank,full_confusion

def cand(name,score,text=None):
    return dict(name=name,score=score,evidence=[dict(text=text or name,ocr_confidence=1)])
def row(cs,ids=('O00001',),status='weak_evidence',id='L1'):
    return dict(id=id,candidates=cs,observations=[dict(id=x,tile='tile_0') for x in ids],status=status,excluded_scope=[cand('Outside Scope',.95)],confirmed=False,physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False)
def report(*rows):return dict(source_sha256='a'*64,rows=list(rows))
class RankingGuard(unittest.TestCase):
    def test_weak_near_tie_preserved_without_changing_scores(self):
        a,b=cand('Alpha Model',.78),cand('Beta Model',.8)
        before=report(row([a]));after=report(row([b,a],status='scope_review'));orig=copy.deepcopy(after)
        r=rerank(before,after)['rows'][0];self.assertEqual(r['candidates'],[a,b]);self.assertEqual(r['status'],'scope_review');self.assertEqual(r['excluded_scope'],orig['rows'][0]['excluded_scope']);self.assertEqual(after,orig);self.assertFalse(r['confirmed'])
    def test_strong_new_read_kept(self):
        a,b=cand('Alpha Model',.84),cand('Beta Model',.90)
        self.assertEqual(rerank(report(row([a])),report(row([b,a])))['rows'][0]['candidates'][0],b)
    def test_large_weak_gap_kept(self):
        a,b=cand('Alpha Model',.70),cand('Beta Model',.82)
        self.assertEqual(rerank(report(row([a])),report(row([b,a])))['rows'][0]['candidates'][0],b)
    def test_merged_and_split_not_retained(self):
        a,b=cand('Alpha Model',.78),cand('Beta Model',.8)
        before=report(row([a]));after=report(row([b,a],('O00001','O00002')))
        self.assertFalse(rerank(before,after)['ranking_audit'])
        self.assertFalse(rerank(before,report(row([b,a]),row([b,a],id='L2')))['ranking_audit'])
    def test_contextual_tie(self):
        a,b=cand('Sample 123 Rally',.845,'Sample 1235 Rally'),cand('Sample 123S Rally',.845,'Sample 1235 Rally')
        out=rerank(report(row([a,b])),report(row([a,b])))
        self.assertEqual(out['rows'][0]['candidates'],[b,a]);self.assertEqual(out['rows'][0]['status'],'ambiguous')
        self.assertFalse(out['automatic_promotion'])
    def test_not_full_or_digit_only(self):
        self.assertFalse(full_confusion(cand('Sample 123S Rally',.845,'Sample 1235')))
        self.assertFalse(full_confusion(cand('Sample 123 Rally',.845,'Sample 128 Rally')))
        self.assertFalse(full_confusion(cand('Sample 123S Rally',.845,'Other 1235 Rally')))
    def test_equal_support_no_reorder(self):
        a=cand('Sample 12S Rally',.845,'Sample 125 Rally');b=cand('Sample 12O Rally',.845,'Sample 120 Rally')
        self.assertFalse(rerank(report(row([a,b])),report(row([a,b])))['ranking_audit'])
    def test_manual_review_unchanged(self):
        a,b=cand('Sample 123 Rally',.845,'Sample 1235 Rally'),cand('Sample 123S Rally',.845,'Sample 1235 Rally')
        self.assertFalse(rerank(report(row([a,b])),report(row([a,b],status='manual_review')))['ranking_audit'])
    def test_different_photo_rejected(self):
        with self.assertRaises(ValueError):rerank(report(),dict(source_sha256='b'*64,rows=[]))
