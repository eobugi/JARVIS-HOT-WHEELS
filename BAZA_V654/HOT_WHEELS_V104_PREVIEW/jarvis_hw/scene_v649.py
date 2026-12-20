"""Opt-in V644 extension; does not change ranking or action gates."""
from .scene_v644 import scan as baseline
from .fusion_v645 import report
from .ambiguity_v575 import valid_score

def scan(raw,refs,*,fusion_margin=.15,**options):
    if not valid_score(fusion_margin): raise ValueError('Invalid fusion margin')
    return report(baseline(raw,refs,**options),fusion_margin)
