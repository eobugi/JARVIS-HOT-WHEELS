"""Conservative title conflict checks for manually reviewed sold evidence only."""
import re
from app.market_match import screen as legacy_screen, contains, norm

def screen(car,title):
    result=legacy_screen(car,title); reasons=[]
    # Explicit code labels can identify mixed alphanumeric codes the older regex misses.
    codes={m.group(1).upper() for m in re.finditer(r'(?i)\b(?:product\s+code|item\s+code|code|produktcode|artikelnummer)\s*[:#-]?\s*([a-z0-9]{5})(?!\w)',title) if any(c.isdigit() for c in m[1]) and any(c.isalpha() for c in m[1])}
    if codes and codes!={car.product_code.upper()}:reasons.append('Conflicting explicitly labelled product code')
    # An explicit apostrophe-year immediately before the same casting is a model-year clue,
    # not a release year. Never infer year from an isolated number elsewhere in the title.
    expected=re.match(r"^['’]([0-9]{2})\s+(.+)$",car.casting)
    if expected:
        tail=norm(expected[2]); years={m[1] for m in re.finditer(r"(?<!\w)['’]([0-9]{2})\s+([^'’]+)",title) if norm(m[2]).startswith(tail+' ') or norm(m[2])==tail}
        if years-{expected[1]}:reasons.append('Conflicting explicit casting model year')
    rare=any(contains(car.series+' '+car.variant,x) for x in ('super treasure hunt','sth','treasure hunt','chase'))
    if rare and any(contains(title,x) for x in ('mainline','basic version','regular version','standard version','kein treasure hunt','no treasure hunt','not a treasure hunt')):reasons.append('Explicit regular variant conflicts with rare variant')
    if reasons:result=dict(result,status='reject',reasons=result['reasons']+reasons)
    return result
