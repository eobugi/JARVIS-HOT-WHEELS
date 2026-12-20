"""EBAY07: German offline drafts, no invented attributes and no remote action."""
from .profit import money
from pathlib import Path
from .identify import photo_evidence
import re
PACKAGE={'sealed':'Originalverpackung ungeöffnet','opened':'Verpackung geöffnet','loose':'Ohne Originalverpackung','damaged':'Verpackung beschädigt'}
COLORS={'red':'Rot','blue':'Blau','green':'Grün','black':'Schwarz','white':'Weiß','yellow':'Gelb','silver':'Silber','gold':'Gold','orange':'Orange','purple':'Violett','pink':'Rosa','brown':'Braun','gray':'Grau','grey':'Grau'}
CONDITION={'new':'Fahrzeug neu','used':'Fahrzeug gebraucht','damaged':'Fahrzeug beschädigt'}
def make_draft(car,price,price_source,condition_note_de,reviewed):
    if reviewed is not True or car.confidence!='confirmed': raise ValueError('Wymagana ręczna weryfikacja')
    if not all(isinstance(v,str) and v.strip() for v in (price_source,condition_note_de)): raise ValueError('Źródło ceny i niemiecki opis stanu wymagane')
    if money(price)<=0: raise ValueError('Cena dodatnia')
    if car.package_condition not in PACKAGE or car.car_condition not in CONDITION: raise ValueError('Nieznany stan; wymagane jawne oznaczenie')
    photos=photo_evidence(list(car.photos))
    title=' '.join(dict.fromkeys([car.manufacturer,car.casting,car.product_code,car.variant,car.year,car.series]))
    if car.package_condition=='sealed': title+=' OVP'
    if len(title)>80:
        # Preserve identity; omit secondary fields rather than cut an identifier.
        title=' '.join(dict.fromkeys([car.manufacturer,car.casting,car.product_code,car.variant]))
    if len(title)>80 or any(ord(c)<32 for c in title): raise ValueError('Tytuł wymaga ręcznego skrócenia')
    desc='\n'.join([f'Modell: {car.casting}',f'Marke: {car.manufacturer}',f'Serie: {car.series}',f'Jahr: {car.year}',f'Produktnummer: {car.product_code}',f'Variante: {car.variant}',f'Farbe: {COLORS.get(car.color.casefold(),car.color)}',PACKAGE[car.package_condition],CONDITION[car.car_condition],f'Zustand: {condition_note_de.strip()}'])
    return {'sku':car.sku,'title':title,'description':desc,'price_eur':str(money(price)),'price_source':price_source,'photos':photos,'marketplace':'EBAY_DE','quantity':1,'state':'LOCAL_DRAFT','missing_for_ebay':['categoryId','category-specific aspects and condition ID','image hosting','inventory location','payment/return/fulfillment policies','seller compliance review'],'publish_permitted':False}
