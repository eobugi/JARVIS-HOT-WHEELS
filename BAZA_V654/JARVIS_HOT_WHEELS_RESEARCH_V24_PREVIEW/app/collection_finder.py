"""EBAY76-79: user-driven sourcing. No network, messages or purchase."""
from .search import ebay_url, iso, Lot
from .profit import money, count, signed_round
from .market_match import contains, canonical_item
from .lot_screen import quantity_hint
from .browser_capture import parse
from dataclasses import asdict
import json
from decimal import Decimal

PROFILES={
 'all':('Sammlungsauflösung','Sammlung','Konvolut','Nachlass','Paket','Sammlung komplett'),
 'sealed':('Sammlungsauflösung OVP','Konvolut OVP','Sammlung originalverpackt','Konvolut ungeöffnet','Sammlung Blister'),
 'premium':('Premium Sammlung','Real Riders Konvolut','Car Culture Sammlung','Boulevard Konvolut'),
 'loose':('Konvolut lose','Sammlung ohne OVP','Konvolut bespielt','Modellautos Sammlung lose'),
}

def links(profile,maximum='',extra=''):
    if profile not in PROFILES or not isinstance(extra,str) or len(extra)>100 or any(ord(c)<32 for c in extra):raise ValueError('Profil lub dodatkowa fraza')
    cap=money(maximum) if maximum!='' else None
    queries=['Hot Wheels '+q+(' '+extra.strip() if extra.strip() else '') for q in PROFILES[profile]]
    return [{'query':q,'url':ebay_url(q,max_price=cap)} for q in queries]

def screen(text,as_of,max_unit,min_qty,max_age):
    ceiling=money(max_unit); count(min_qty);count(max_age,True)
    if min_qty<2 or min_qty>1000 or max_age>365:raise ValueError('Limit sztuk lub wieku obserwacji')
    end=iso(as_of); out=[]
    for r in parse(text,as_of):
        qty=quantity_hint(r['title']); age=(end-iso(r['date'])).days
        ambiguous=any(contains(r['title'],t) for t in ('auswahl','zur auswahl','je stück','pro stück','pro auto','einzelpreis','stückpreis','je auto','wahl','pick your'))
        cost=money(r['total']) if r['total'] is not None else None
        unit=signed_round(cost/qty) if cost is not None and qty and not ambiguous else None
        reasons=[]
        if age>max_age:reasons.append('Stara obserwacja')
        if ambiguous:reasons.append('Możliwa cena jednostkowa lub wybór')
        if r['kind']!='fixed':reasons.append('Brak ceny Kup teraz')
        if cost is None:reasons.append('Brak pełnego kosztu')
        if qty is None:reasons.append('Nieznana liczba sztuk')
        elif qty<min_qty:reasons.append('Za mała kolekcja')
        if unit is not None and cost>ceiling*qty:reasons.append('Powyżej limitu kosztu sztuki')
        out.append({**r,'quantity_hint':qty,'age_days':age,'unit_hint':str(unit) if unit is not None else None,'priority':'review_first' if not reasons else 'check_or_skip','reasons':reasons,'verified':False})
    return sorted(out,key=lambda r:(r['priority']!='review_first',Decimal(r['unit_hint']) if r['unit_hint'] is not None else Decimal('Infinity'),r['id']))

def seller_questions(quantity_known,condition_known,photos_known,delivery_known,pickup):
    if any(type(x) is not bool for x in (quantity_known,condition_known,photos_known,delivery_known,pickup)):raise ValueError('Wybierz zakres pytań')
    questions=[]
    if not quantity_known:questions.append('Wie viele Hot Wheels sind genau im gesamten Konvolut enthalten?')
    if not condition_known:questions.append('Sind die Fahrzeuge originalverpackt? Gibt es beschädigte Blister, Karten oder Fahrzeuge?')
    if not photos_known:questions.append('Könnten Sie mir bitte Fotos aller Fahrzeuge und der Rückseiten der Verpackungen schicken?')
    if not delivery_known:questions.append('Wie hoch wären die Versandkosten für das gesamte Konvolut nach Deutschland?')
    if pickup:questions.append('Wäre eine Abholung möglich? In welcher Postleitzahlregion befindet sich die Sammlung und wie groß bzw. schwer wäre das Paket?')
    if not questions:raise ValueError('Nie wybrano pytań')
    return 'Guten Tag,\n\nich interessiere mich für Ihre Hot-Wheels-Sammlung und hätte noch ein paar Fragen:\n\n'+'\n'.join(questions)+'\n\nVielen Dank im Voraus.\nViele Grüße\nAdam'

def save_selected(opportunities,text,as_of,item_id,quantity,transport,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź dostępność, liczbę, cenę całej kolekcji i transport')
    count(quantity)
    if not 2<=quantity<=10000:raise ValueError('Liczba sztuk 2 do 10000')
    rows={r['id']:r for r in parse(text,as_of)};r=rows.get(item_id)
    if not r or r['kind']!='fixed':raise ValueError('Wybierz obserwację Kup teraz')
    if any(contains(r['title'],t) for t in ('auswahl','zur auswahl','pro stück','je stück','einzelpreis','stückpreis','pro auto','je auto','wahl','pick your')):raise ValueError('Możliwa cena jednostkowa lub wybór; nie zapisuję jako kolekcji')
    lot=Lot('EBAY-'+r['id'],r['title'],r['url'],r['date'],r['price'],str(money(transport)),quantity,{})
    return opportunities.add(json.dumps([asdict(lot)],ensure_ascii=False))
