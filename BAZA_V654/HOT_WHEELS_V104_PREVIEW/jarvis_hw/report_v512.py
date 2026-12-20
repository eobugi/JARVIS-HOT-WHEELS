"""Distinguish pre-curation timing from total processing time."""
def timing(pre, grouping, baseline):
    return dict(precuration_seconds=pre,grouping_seconds=grouping,
                baseline_seconds=baseline,measured_seconds=pre+grouping+baseline,
                timing_scope='local stages; excludes final report assembly',speedup_verified=False)
