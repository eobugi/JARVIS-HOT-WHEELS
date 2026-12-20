"""Keep local preview rows non-actionable even after nested reporting."""
def seal(report):
    result=dict(report, confirmed=False, valuation_allowed=False)
    for name in ('rows','deferred'):
        result[name]=[dict(r, confirmed=False, valuation_allowed=False) for r in result.get(name,[])]
    return result
