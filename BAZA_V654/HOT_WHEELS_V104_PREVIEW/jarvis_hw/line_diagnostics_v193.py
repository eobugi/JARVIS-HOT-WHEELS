"""Descriptive text error categories; no inferred causes or candidate promotion."""
import re
from collections import Counter
from .transcription_v183 import strict_text
from .label_enhance_v182 import MODES


def tokens(text):return set(re.findall(r'[^\W_]+',strict_text(text)))


def category(expected,texts):
    if not texts:return 'no_text'
    if any(strict_text(t)==strict_text(expected) for t in texts):return 'exact'
    known=tokens(expected)
    if any(known & tokens(t) for t in texts):return 'token_overlap'
    return 'no_exact_token_overlap'


def summarize(comparison):
    if comparison.get('schema')!='jarvis-line-compare-v192' or comparison.get('automatic_promotion') is not False:raise ValueError('Invalid comparison')
    by_mode={}
    for m in MODES:
        by_mode[m]={side:dict(Counter(category(r['expected'],r[side][m]) for r in comparison['rows'])) for side in ('baseline','trial')}
    return dict(schema='jarvis-line-diagnostics-v193',labels=comparison['labels'],by_mode=by_mode,causal_explanation_verified=False,automatic_promotion=False)
