"""Experimental review-only suggestion gate. Never confirm identity or variant."""
from decimal import Decimal
from .rank_protocol_v200 import POLICY
from .transcription_v183 import strict_text
from .evidence import FLAGS

def decision(row):
    cs=row['candidates']; ex=row['excluded_scope']
    def result(reason,name=None):
        return dict(suggestion=name,reason=reason,review_required=True,confirmed=False,**FLAGS)
    if not cs:return result('no_eligible_candidate')
    if row['status']!='manual_review':return result('ambiguous_or_weak_or_scope')
    top=cs[0];score=Decimal(str(top['score']))
    if score<Decimal(str(POLICY['minimum_score'])):return result('score_below_gate')
    margin=Decimal(str(POLICY['minimum_margin']))
    if any(score-Decimal(str(x['score']))<margin for x in cs[1:]+ex):return result('near_competitor')
    exact=any(e['ocr_confidence']>=POLICY['minimum_ocr'] and not e.get('components') and not e.get('method') and strict_text(e['text'])==strict_text(top['name']) for e in top['evidence'])
    if not exact:return result('no_exact_full_line')
    return result('exact_line_review_only',top['name'])

def decisions(report):
    return {r['id']:decision(r) for r in report['rows']}
