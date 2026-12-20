"""Restrict individual sold evidence to direct listing URLs, not variant selectors."""
import re
from urllib.parse import urlsplit,parse_qsl
from app.market_match import canonical_item as legacy_item

def canonical_item(url):
    canonical,key=legacy_item(url);p=urlsplit(url)
    if not re.fullmatch(r'/itm/(?:[^/]+/)?[0-9]{9,15}/?',p.path):raise ValueError('Invalid direct listing path')
    if any(k.casefold() in ('var','variation','variationid','variation_id') for k,v in parse_qsl(p.query,keep_blank_values=True)):
        raise ValueError('Variant-selecting URL not individual sale evidence')
    return canonical,key
