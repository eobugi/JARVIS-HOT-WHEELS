"""Explicit local-only diagnostic status, never grants action permission."""
def diagnostics(report, pixels, excluded, preflight_s, scan_s):
    return dict(report,resource_diagnostics=dict(reference_pixels=pixels,excluded_query_parent=excluded,preflight_seconds=preflight_s,scan_seconds=scan_s,benchmark_verified=False),confirmed=False,valuation_allowed=False)
