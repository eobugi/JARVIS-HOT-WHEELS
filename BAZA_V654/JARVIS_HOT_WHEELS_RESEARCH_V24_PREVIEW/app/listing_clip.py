"""Offline preview of explicitly supplied German listing snippets, never fetches a URL.
No claim of current availability, no sale evidence, no automatic approval.
"""
import csv
import io
import re
from .market_match import canonical_item
from .search import iso
from .profit import money
from . import browser_capture

AMOUNT = r'(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]{2}'
EUR = rf'(?:EUR\s*({AMOUNT})|({AMOUNT})\s*€)'
PRICE = re.compile(rf'(?:Preis:\s*)?{EUR}', re.I)
SHIPPING = re.compile(rf'(?:\+\s*)?(?:Versand(?:kosten)?:\s*{EUR}|{EUR}\s+(?:für\s+)?Versand(?:kosten)?)', re.I)
FREE = re.compile(r'(?:Kostenloser Versand|Gratis Versand|Versand kostenlos|Versand: kostenlos)', re.I)
FIXED = re.compile(r'(?:Sofort[- ]Kaufen|Jetzt kaufen)', re.I)
AUCTION = re.compile(r'(?:Gebot abgeben|\d+\s+Gebote?|Auktion)', re.I)
STOP = re.compile(r'\b(?:verkauft|beendet|nicht mehr verfügbar|nicht verfügbar|ausverkauft|nicht mehr erhältlich)\b', re.I)
RANGE = re.compile(r'(?:\bab\s+EUR|\bab\s+[0-9]|\bbis\s+EUR|\bpro\s+Stück|\bje\s+Stück|\bStückpreis|\bzur Auswahl|\bPreis pro|\boder mehr)', re.I)
OTHER_CURRENCY = re.compile(r'(?:\b(?:USD|GBP|CHF|CAD|AUD|PLN)\b|\$|£)', re.I)


def _amount(match):
    value = next(x for x in match.groups() if x is not None)
    return str(money(value.replace('.', '').replace(',', '.')))


def preview(text, observed_on):
    iso(observed_on)
    if not isinstance(text, str) or len(text.encode('utf-8')) > 250000:
        raise ValueError('Limit tekstu 250 KB')
    blocks = []
    current = None
    for line in text.splitlines():
        line = ' '.join(line.split())
        if not line:
            continue
        if len(line) > 4000:
            raise ValueError('Za długi wiersz')
        if line.startswith(('https://', 'http://')):
            url, key = canonical_item(line)
            current = {'id': key, 'url': url, 'lines': []}
            blocks.append(current)
            if len(blocks) > 100:
                raise ValueError('Limit 100 ofert')
        elif current is None:
            raise ValueError('Zacznij blok bezpośrednim adresem oferty eBay.de')
        else:
            current['lines'].append(line)
    if not blocks:
        raise ValueError('Brak ofert')
    out = []
    for block in blocks:
        lines = block['lines']
        title = lines[0] if lines else ''
        details = lines[1:]
        reasons = []
        if not title or len(title) > 300 or not re.search(r'\bhot[ -]+wheels\b', title, re.I):
            reasons.append('Pierwszy wiersz po URL musi być tytułem Hot Wheels')
        if any(STOP.search(x) for x in lines):
            reasons.append('Możliwa oferta zakończona lub niedostępna')
        if any(RANGE.search(x) for x in lines):
            reasons.append('Możliwa cena od / za sztukę / wybór wariantu')
        if any(OTHER_CURRENCY.search(x) for x in details):
            reasons.append('Inna waluta lub przeliczenie walutowe')
        prices, shipping = set(), set()
        for line in details:
            if m := PRICE.fullmatch(line):
                prices.add(_amount(m))
            elif m := SHIPPING.fullmatch(line):
                shipping.add(_amount(m))
            elif FREE.fullmatch(line):
                shipping.add('0.00')
            elif re.search(r'(?:EUR|€)', line, re.I):
                # Discount, range, combined price/fees, or unsupported money layout.
                reasons.append('Niejednoznaczny dodatkowy wiersz z kwotą')
        if len(prices) != 1:
            reasons.append('Brak jednej jednoznacznej ceny przedmiotu')
        if len(shipping) > 1:
            reasons.append('Sprzeczne koszty dostawy')
        fixed = any(FIXED.fullmatch(x) for x in details)
        auction = any(AUCTION.fullmatch(x) for x in details)
        kind = 'fixed' if fixed and not auction else 'auction' if auction and not fixed else 'unknown'
        if kind == 'unknown':
            reasons.append('Brak jednoznacznego rodzaju oferty')
        row = dict(id=block['id'], url=block['url'], title=title, format=kind,
                   price=next(iter(prices)) if len(prices) == 1 else None,
                   shipping=next(iter(shipping)) if len(shipping) == 1 else None,
                   date=observed_on, reasons=list(dict.fromkeys(reasons)),
                   source='user_supplied_listing_clip_unverified', verified=False)
        out.append(row)
    counts = {}
    for row in out:
        counts[row['id']] = counts.get(row['id'], 0) + 1
    for row in out:
        if counts[row['id']] > 1:
            row['reasons'].append('Powtórzony identyfikator; pozostaw tylko jedną sprawdzoną obserwację')
        row['eligible'] = not row['reasons']
    return out


def selected_tsv(text, observed_on, selected, confirmed):
    if confirmed is not True:
        raise ValueError('Potwierdź zgodność z ręcznie skopiowanym źródłem')
    rows = preview(text, observed_on)
    if not isinstance(selected, (list, tuple)) or not selected or len(set(selected)) != len(selected):
        raise ValueError('Wybierz obserwacje bez powtórzeń')
    allowed = {r['id']: r for r in rows if r['eligible']}
    if not set(selected) <= set(allowed):
        raise ValueError('Wybrano obserwację z blokadą lub nieznanym ID')
    f = io.StringIO(newline='')
    w = csv.writer(f, delimiter='\t', lineterminator='\n')
    w.writerow(browser_capture.HEADER)
    for key in selected:
        r = allowed[key]
        w.writerow([r[k] or '' for k in browser_capture.HEADER])
    text = f.getvalue()
    browser_capture.parse(text, observed_on)
    return text
