"""Read-only physical shelf count from scanned or typed individual SKU values."""
from collections import Counter

def compare(locations,location,text):
    if not location or not location.strip() or len(text)>200000:raise ValueError('Wymagana dokładna półka i lista SKU')
    seen=Counter(x.strip() for x in text.splitlines() if x.strip())
    if sum(seen.values())>10000:raise ValueError('Limit 10000 odczytów')
    all_rows={r['sku']:r for r in locations.rows()}; expected={s for s,r in all_rows.items() if r['location'].casefold()==location.casefold()}; found=set(seen)
    return dict(location=location,expected=len(expected),scans=sum(seen.values()),matched=sorted(expected&found),missing=sorted(expected-found),other_location=[dict(sku=s,location=all_rows[s]['location']) for s in sorted(found-expected) if s in all_rows],unknown_or_sold=sorted(found-set(all_rows)),duplicates={s:n for s,n in sorted(seen.items()) if n>1},read_only=True)
