"""Explicit scope for reduced downstream reference volume."""
def volume(audit):
    eligible=audit['input_references']-audit['excluded_parent']-audit['excluded_pixels']
    return dict(eligible_references=eligible,forwarded_references=audit['forwarded'],removed_by_pixel_grouping=eligible-audit['forwarded'],speedup_verified=False)
