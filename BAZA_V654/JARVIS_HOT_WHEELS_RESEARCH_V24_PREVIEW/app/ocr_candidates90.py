"""Conservative name-only candidates. No guessed product code, color or release year."""
import re
from .market_match import norm,contains
# Names from Adam's second batch of OCR results; no claim of complete catalog.
NAMES=("'55 Chevy Bel Air Gasser",'Nissan Skyline RS (KDR30)','Toyota Supra',"Custom '70 Honda N600",'Toyota Land Cruiser 80',"'20 Toyota Tacoma","'56 Ford F-100","'73 Ford Falcon XB")
SERIES={"HW Workshop":('hw workshop','workshop','wurkshop'), 'Nightburnerz':('nightburnerz',), 'HW J-Imports':('hw j imports','hwj imports','kw j imports'), 'Then and Now':('then and now','then i now'), 'HW Hot Trucks':('hw hot trucks','aw hot trucks'), 'HW Metro':('hw metro',), 'HW Flames':('hw flames','hw flame'), "HW: The '90s":('hw the 90s',)}
BRANDS=r'(?:Acura|Audi|BMW|Chevrolet|Chevy|Datsun|Dodge|Ford|Honda|Jaguar|Jeep|Lamborghini|Land Rover|Mazda|Mercedes(?:-Benz)?|Mitsubishi|Nissan|Porsche|Subaru|Toyota|Volkswagen|Volvo)'
def clean(text):
    # Only repair a visually confusable brand token immediately before TACOMA.
    text=re.sub(r'\bTOY(?:[O0ΟОПΠ]|[O0ΟО][ПΠ])T[AА]\s+TACOMA\b', 'TOYOTA TACOMA', text, flags=re.I)
    text=re.sub(r'\bTOY[ПΠ][TТ][AА]\s+TACOMA\b', 'TOYOTA TACOMA', text, flags=re.I)
    n=' '+norm(text)+' '
    for a,b in [(' hwj imports ',' hw j imports '),(' aldi sport qhattro ',' audi sport quattro '),(' toy ta tacoma ',' toyota tacoma '),(' toyta tacoma ',' toyota tacoma '),(' toyota mattel 20 toy ta tacoma ',' 20 toyota tacoma ')]:
        if a.startswith(' aldi') and ' rally champs ' not in n:continue
        n=n.replace(a,b)
    # Cyrillic-looking OCR error is normalized away by norm; handle the source string first.
    return n.strip()

def candidate(lines):
    raw=' '.join(lines)
    text=clean(raw)
    names=[name for name in NAMES if contains(text,name)]
    if len(names)>1:return None
    if not names:
        # For unknown cars only use an isolated clean OCR line, not arbitrary slogans.
        for line in lines:
            line=line.strip().replace('’',"'")
            if re.fullmatch(r"(?:Custom\s+)?(?:'\d{2}\s+)?"+BRANDS+r"\s+[A-Za-z0-9][A-Za-z0-9 .()/-]{1,39}",line,re.I) and not re.search(r'\b(?:logo|racing|copyright|mattel|wheels|series|club|garage|shop)\b',line,re.I):
                names.append(line)
        if len(set(map(norm,names)))!=1:return None
    series=[s for s,aliases in SERIES.items() if any(contains(text,a) for a in aliases)]
    if len(series)>1:return None
    # A model-only suggestion is not an exact release. No arbitrary inferred color or code.
    ordinals=set(re.findall(r'(?<!\d)(\d{1,2}/(?:5|10|12))(?!\d)',raw))
    collectors=set(re.findall(r'(?<!\d)(\d{1,3}/250)(?!\d)',raw))
    marks=[]
    for mark in ('Isky Racing Cams','Mooneyes','Falken','Turbo'):
        if contains(text,mark):marks.append(mark)
    notes='Kandydat nazwy z OCR, bez potwierdzenia wydania i stanu.'
    if len(collectors)==1:notes+=' Numer kolekcjonerski: '+next(iter(collectors))+'.'
    return dict(casting=names[0],series=series[0] if series else '',series_no=next(iter(ordinals)) if len(ordinals)==1 else '',color='',markings=', '.join(marks),year_candidate='',code_candidate='',notes=notes)
