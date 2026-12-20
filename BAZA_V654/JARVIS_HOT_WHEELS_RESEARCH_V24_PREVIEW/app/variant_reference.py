"""EBAY56: curated, source-linked candidates, never a confirmation of a physical car."""
import json
from pathlib import Path
from .market_match import norm,contains,model_tokens
ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
def references():
    return json.loads((ROOT/'variant_references.json').read_text(encoding='utf-8'))
def lookup(casting,series='',color='',markings='',code=''):
    if not casting.strip() and not code.strip():raise ValueError('Podaj model lub kod')
    if casting and not model_tokens(casting):raise ValueError('Podaj pełną nazwę modelu')
    out=[]
    for r in references():
        if casting and not all(x in set(norm(r['casting']).split()) for x in model_tokens(casting)):continue
        if code and r['code'].casefold()!=code.casefold():continue
        if series and norm(series)!=norm(r['series']):continue
        if color and norm(color)!=norm(r['color']):continue
        if markings and not contains(r['markings'],markings):continue
        out.append(dict(r,confirmed=False))
    return out


def for_car(car):
    """Narrow by observed series and ordinal; leave unverified color/code untouched."""
    import re
    ordinal=re.match(r'^\s*(\d+/\d+)\b',car.variant)
    found=lookup(car.casting or car.name,series=car.series,color=car.color,code=car.product_code)
    return [r for r in found if not ordinal or r['series_no']==ordinal.group(1)]


def review_options(car):
    """Return source-linked options and explicit conflicts, not an identification."""
    import re
    name=car.casting or car.name
    if not model_tokens(name):return []
    found=lookup(name)
    exact=[r for r in found if norm(r['casting'])==norm(name)]
    if exact:found=exact
    ordinal=re.match(r'^\s*(\d+/\d+)\b',car.variant)
    nums=set(re.findall(r'(?<!\d)\d{1,3}/250(?!\d)',car.source))
    annual=next(iter(nums)) if len(nums)==1 else ''
    def series_match(a,b):
        a,b=norm(a),norm(b)
        return a==b or (a=='hw workshop' and b.startswith('hw workshop '))
    result=[]
    for r in found:
        good=[]; conflicts=[]; unknown=[]
        for label,actual,expected in [('seria',car.series,r['series']),('numer podserii',ordinal.group(1) if ordinal else '',r['series_no']),('numer roczny',annual,r.get('collector_no','')),('kolor',car.color,r['color']),('rok',car.year,r['year']),('kod',car.product_code,r['code'])]:
            if not actual or not expected:unknown.append(label);continue
            equal=series_match(actual,expected) if label=='seria' else norm(actual)==norm(expected)
            (good if equal else conflicts).append(label)
        result.append(dict(r,agreements=good,conflicts=conflicts,unknown=unknown,confirmed=False))
    return sorted(result,key=lambda r:(len(r['conflicts']),-len(r['agreements']),r['code']))


def prefill(car,code):
    """Prepare an editable review form; never update the database or infer condition."""
    from dataclasses import replace
    rows=[r for r in review_options(car) if r['code']==code]
    if len(rows)!=1:raise ValueError('Nieznany kandydat dla tego modelu')
    r=rows[0]
    if r['conflicts']:raise ValueError('Sprzeczne dane: najpierw sprawdź odczyt i fizyczne zdjęcie')
    if car.confidence=='confirmed':raise ValueError('Nie zmieniaj potwierdzonego wariantu z podglądu')
    return replace(car,casting=r['casting'],series=r['series'],year=r['year'],product_code=r['code'],color=r['color'],variant=' '.join(filter(None,[r['series_no'],r['markings']])),source=('Kandydat: '+r['source']+' | '+car.source)[:2000].strip(),confidence='tentative')
