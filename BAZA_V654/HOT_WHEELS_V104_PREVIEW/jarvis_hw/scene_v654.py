"""Optional quality-aware diagnostic extension of V649."""
from .scene_v649 import scan as baseline
from .reference_quality_v585 import catalog
from .reliability_v650 import report
from .ambiguity_v575 import valid_score


def scan(raw, refs, *, fusion_margin=.15, **options):
    if not valid_score(fusion_margin):
        raise ValueError('Invalid fusion margin')
    refs, metrics = catalog(refs)
    return report(baseline(raw, refs, fusion_margin=fusion_margin, **options), metrics, fusion_margin)
