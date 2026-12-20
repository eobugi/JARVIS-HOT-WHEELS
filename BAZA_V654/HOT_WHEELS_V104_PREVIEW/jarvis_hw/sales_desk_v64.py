"""Self-contained local review HTML for staged individual sales; explicit decisions."""
import json,html
from .sales_intake_v62 import verify
from .sold_evidence_v59 import validate_lot
from .transfer import encoded
from .workflow import digest

def render(lot,p):
    rows=verify(lot,p); cars={c.sku:c for c in validate_lot(lot)}; esc=lambda x:html.escape(str(x),quote=True)
    out=['<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; connect-src \'none\'; form-action \'none\'"><title>JARVIS V64</title><style>body{font:16px system-ui;max-width:1000px;margin:2rem auto;padding:0 1rem}article{border:1px solid #888;padding:1rem;margin:1rem 0;border-radius:8px}small{overflow-wrap:anywhere}button{padding:.7rem}</style><h1>Przegląd dowodów sprzedaży</h1><p>Źródła niezweryfikowane automatycznie. Sprawdź dokładny wariant, stan, rzeczywistą cenę i datę. Wybór nie zatwierdza wyceny.</p>']
    for r in rows:
        x=r['row']; c=cars.get(x['sku']); expected=' | '.join((c.casting,c.product_code,c.year,c.series,c.variant,c.color,c.package_condition,c.car_condition)) if c else 'Brak rozpoznanej pozycji'; disabled=' disabled' if r['blockers'] else ''
        out.append(f'<article><label><input type="checkbox" data-id="{esc(r["id"])}"{disabled}> {esc(r["id"])} | {esc(x["title"])}</label><p>{esc(x["kind"])} | {esc(x["sold_date"])} | EUR {esc(x["item_eur"])} + {esc(x["shipping_eur"])} wysyłka</p><p>Oczekiwana tożsamość: {esc(expected)}</p><p>SKU: {esc(x["sku"])} | {esc(x["evidence"])}</p><small>{esc(x["url"])}<br>{esc(x["review_note"])}</small><p>Blokady: {esc("; ".join(r["blockers"]) or "brak automatycznej blokady")}</p></article>')
    out.append('<label><input id="confirm" type="checkbox"> Ręcznie sprawdziłem wszystkie wybrane pozycje i ich źródła.</label><p><button id="save">Zapisz decyzje JSON</button></p><p id="status" role="status"></p>')
    out.append('<script>const hash='+json.dumps(digest(encoded(p)))+';document.getElementById("save").onclick=()=>{const ids=[...document.querySelectorAll("input[data-id]:checked:not(:disabled)")].map(x=>x.dataset.id);const s=document.getElementById("status");if(!document.getElementById("confirm").checked||!ids.length){s.textContent="Wymagany ręczny przegląd i wybór.";return;}const a=document.createElement("a");const u=URL.createObjectURL(new Blob([JSON.stringify({stage_sha256:hash,accepted:ids})],{type:"application/json"}));a.href=u;a.download="sales_decisions.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);s.textContent="Przygotowano decyzje do lokalnego importu.";};</script></html>')
    return '\n'.join(out)
