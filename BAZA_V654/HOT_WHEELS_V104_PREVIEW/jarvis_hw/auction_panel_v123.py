"""Polish offline HTML panel from replay-verified local journal. No external resources."""
from html import escape
from .auction_state_v122 import audit

REASONS={'brand_not_explicit':'Brak jawnej marki','phrase_mismatch':'Fraza nie pasuje','not_active_auction':'Brak aktywnej aukcji','outside_end_window_or_unknown':'Termin poza zakresem lub nieznany','cost_over_limit_or_unknown':'Koszt poza limitem lub nieznany','quantity_below_limit_or_unknown':'Liczba poniżej limitu lub nieznana'}

def money(c):return 'nieznany' if c is None else f'{c//100},{c%100:02d} EUR'
def esc(x):return escape(str(x),quote=True)

def render(path):
    a=audit(path);last=a['runs'][-1]['record'] if a['runs'] else None
    out=['<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>JARVIS | Monitor aukcji PREVIEW</title><style>body{font:16px system-ui;margin:1.5rem;color:#172131;background:#f6f7fa}main{max-width:1000px;margin:auto}section{background:white;padding:1rem;margin:1rem 0;border-radius:8px}article{border-top:1px solid #ccc;padding:1rem 0;overflow-wrap:anywhere}small{color:#495668}</style><main><h1>Monitor aukcji | PREVIEW</h1><p>OFFLINE. Dane niezweryfikowane u źródła. Nie wysłano powiadomień. Brak automatycznej licytacji.</p>']
    if not last:out.append('<section>Brak zapisanych odczytów.</section>')
    else:
        r=last['result']['report'];source={'synthetic_fixture':'DANE SYNTETYCZNE','manual_review':'Ręczny zapis','authorized_export':'Deklarowany autoryzowany eksport'}[r['source']]
        out.append(f'<section><h2>{source}</h2><p>Stan z: {esc(r["as_of"])}. Ceny to bieżące oferty z zapisu, nie ceny sprzedaży. Brak oferty w zapisie nie oznacza sprzedaży.</p><p>Liczba zapisów: {len(a["runs"])}. Lokalne zamiary alarmu: {len(a["intents"])}.</p></section><section><h2>Ostatnie aukcje</h2>')
        for row in r['rows']:
            reasons=', '.join(REASONS.get(x,x) for x in row['reasons']) or 'Spełnia filtry z chwili zapisu'
            out.append(f'<article><h3>{esc(row["title"])}</h3><p>ID: {esc(row["id"])} | Koszt z wysyłką: {money(row["current_total_cents"])} | Deklarowana liczba: {esc(row["declared_quantity"] if row["declared_quantity"] is not None else "nieznana")}</p><p>Pozostałe sekundy w chwili zapisu: {esc(row["remaining_seconds"] if row["remaining_seconds"] is not None else "nieznane")}. {esc(reasons)}</p><small>{esc(row["url"])}</small></article>')
        out.append('</section><section><h2>Historia planowanych alarmów (nie wysłano)</h2>')
        for e in reversed(a['intents']):out.append(f'<article>{esc(e["title"])} | {"Pilny" if e["priority"]=="urgent" else "Zwykły"} | {esc(e["as_of"])} | {money(e["current_total_cents"])} | Niewysłany</article>')
        out.append('</section>')
    out.append('</main></html>');return '\n'.join(out)
