"""Local business dashboard. Read-only calculations; no network, bids, journal writes or sends."""
import argparse
import html
import json
from decimal import Decimal
from pathlib import Path
from . import opportunity_alert_v334 as alerts
from .auction_watch_v119 import snapshot,timestamp
from .transfer import encoded,write_new
from .workflow import read_input,digest
from .collection_operator_v169 import write_html

GROUPS=(('single','ranked','Pojedyncze okazje'),('collection','ranked_full','Kolekcje: pełna wycena'),('collection','ranked_partial','Kolekcje: częściowa wycena'),('single','review_queue','Pojedyncze: do sprawdzenia'),('collection','review_queue','Kolekcje: do sprawdzenia'),('single','excluded','Pojedyncze: odrzucone'),('collection','excluded','Kolekcje: odrzucone'))
STATES={'filtered':'Poza filtrami','needs_listing_review':'Brak zweryfikowanego opisu','invalid_or_changed_evidence':'Nieprawidłowe lub zmienione dowody','needs_sold_comparisons':'Brak porównań sprzedaży','insufficient_coverage':'Za mało wycenionych modeli','no_assumed_sales':'Brak założonej sprzedaży','below_scenario_target':'Poniżej celu scenariusza','below_profit_or_budget_target':'Poniżej celu zysku lub budżetu','candidate_for_manual_review':'Kandydat do ręcznej decyzji','full_valuation_manual_review':'Pełna wycena, do sprawdzenia','partial_valuation_manual_review':'Częściowa wycena, do sprawdzenia'}
BANDS={'recent_7':'0–7 dni','mixed_30':'0–30 dni','supplement_only_30':'8–30 dni','supplement_8_30':'8–30 dni','insufficient':'Za mało porównań'}
REASONS={'query_mismatch':'Brak zgodności frazy','unsupported_format':'Nieobsługiwany format','end_window_or_unknown':'Poza oknem czasu lub nieznany koniec','cost_over_limit_or_unknown':'Koszt nieznany lub ponad limit','not_single_car':'Więcej niż jeden samochód','brand_mismatch':'Niezgodna marka','not_collection_or_below_quantity':'Brak kolekcji lub za mała liczba','not_active_auction':'Brak aktywnej licytacji','outside_end_window_or_unknown':'Poza oknem czasu lub nieznany koniec'}

# V335: one reproducible source for ranking and alarm previews.
def build(current,single_policy,collection_policy,bundles,now,costs,alarm_policy):
    captured=snapshot(current)
    planned=alerts.plan(current,single_policy,collection_policy,bundles,now,costs,alarm_policy)
    report=dict(schema='jarvis-business-panel-v339',as_of=now,captured_at=current['captured_at'],age_seconds=(timestamp(now)-captured).total_seconds(),source=current['source'],snapshot_sha256=planned['snapshot_sha256'],policy_sha256=planned['policy_sha256'],bundles_sha256=digest(encoded(bundles)),listing_count=len(current['rows']),single=planned['single'],collection=planned['collection'],intents=planned['intents'],alarm_policy=dict(alarm_policy),source_verified=False,live_network=False,notifications_sent=False,automatic_bid=False,monitor_started=False)
    return report

# V336: table data, disjoint groups per search (not across searches).
def groups(report):
    return [(label,report[k][g]) for k,g,label in GROUPS]

def summary(report):
    return dict(listings=report['listing_count'],single=len(report['single']['ranked']),full=len(report['collection']['ranked_full']),partial=len(report['collection']['ranked_partial']),review=len({x['id'] for k in ('single','collection') for x in report[k]['review_queue']}),intents=len(report['intents']))

# V337: only selected comparison evidence and honest coverage.
def comparisons(row):
    v=row.get('valuation')
    if not v:return []
    if 'rows' in v:
        return [dict(model=r['model'],basis=r['basis'],samples=r['samples'],prices=r['observed_item_eur'],sales=r['selected_sales']) for r in v['rows']]
    return [dict(model=v['model'],basis=v['basis'],samples=v['samples'],prices=v['observed_item_eur'],sales=v['sales'])]

# V338: local static HTML, no external scripts, resources or actions.
def render(report):
    if report.get('schema')!='jarvis-business-panel-v339' or any(report.get(k) is not False for k in ('source_verified','live_network','notifications_sent','automatic_bid','monitor_started')):raise ValueError('Offline report required')
    e=lambda v:html.escape(str(v),quote=True)
    def euro(v):return 'Brak danych' if v is None else e(f'{Decimal(v):.2f}'.replace('.',','))+' €'
    def evidence(row):
        blocks=[]
        for c in comparisons(row):
            prices=c['prices']; stats='Brak podstawy wyceny' if prices is None else 'Min / mediana / max: '+' / '.join(euro(prices[k]) for k in ('low','median','high'))
            sales=''.join('<li>'+e(x['sold_date'])+' | '+euro(x['item_eur'])+' + dostawa '+euro(x['shipping_eur'])+' | '+e(x['url'])+'</li>' for x in c['sales'])
            blocks.append('<h4>'+e(c['model'])+'</h4><p>'+e(BANDS.get(c['basis'],c['basis']))+' | próbki: '+e(c['samples'])+' | '+stats+'</p><ul>'+sales+'</ul>')
        return ''.join(blocks) or '<p>Brak danych porównawczych.</p>'
    def row_html(row):
        v=row.get('valuation') or {}; f=v.get('forecast') or {}; total=row['current_total_cents']; quantity=v.get('quantity'); coverage=(f"{v['priced']}/{quantity}" if quantity is not None else ('1/1' if v.get('observed_item_eur') else 'Brak danych'))
        reasons='; '.join(REASONS.get(x,x) for x in row['reasons'])
        return '<article><h3>'+e(row['title'])+'</h3><p class="muted">'+e(row['url'])+' | '+e(STATES.get(row['state'],row['state']))+'</p><div class="metrics"><div>Zakup z dostawą<strong>'+euro(Decimal(total)/100 if total is not None else None)+'</strong></div><div>Przychód prognozowany<strong>'+euro(f.get('gross_eur'))+'</strong></div><div>Zysk przed podatkiem<strong>'+euro(f.get('profit_before_tax_eur'))+'</strong></div><div>Limit ceny aukcji<strong>'+euro(v.get('maximum_bid_eur'))+'</strong></div><div>Pokrycie wyceną<strong>'+e(coverage)+'</strong></div><div>Czas do końca w chwili analizy<strong>'+e(row['remaining_seconds'] if row['remaining_seconds'] is not None else 'Brak danych')+' s</strong></div></div><p>'+e(reasons)+'</p><details><summary>Porównania sprzedaży i dowody</summary>'+evidence(row)+'</details></article>'
    s=summary(report);labels={'listings':'Oferty w migawce','single':'Pojedyncze okazje','full':'Pełne kolekcje','partial':'Częściowe kolekcje','review':'Unikalne oferty do sprawdzenia','intents':'Propozycje alarmów'}
    cards=''.join('<div>'+label+'<strong>'+e(s[k])+'</strong></div>' for k,label in labels.items())
    nav=''.join(f'<a href="#g{i}">'+e(label)+' ('+e(len(rows))+')</a>' for i,(label,rows) in enumerate(groups(report)))+'<a href="#alarms">Alarmy</a>'
    sections=''.join(f'<section id="g{i}"><h2>'+e(label)+' ('+e(len(rows))+')</h2>'+(''.join(row_html(r) for r in rows) or '<p>Brak ofert w tej grupie.</p>')+'</section>' for i,(label,rows) in enumerate(groups(report)))
    sounds={'incoming':'Incoming','cashregister':'Cash Register','magic':'Magic'}
    alarm_rows=''.join('<article><h3>'+e(sounds.get(i['sound'],i['sound']))+' | NIE WYSŁANO</h3><p class="message">'+e(i['message'])+'</p></article>' for i in report['intents']) or '<p>Brak propozycji alarmów.</p>'
    policy=report['alarm_policy'];alarm_info=f"Limit na cykl: {e(policy['max_per_cycle'])}. Plan pokazuje wszystkich kandydatów przed limitem i deduplikacją. Dziennik nie został zmieniony."
    source={'synthetic_fixture':'DANE TESTOWE (fikcyjne)','manual_review':'Ręcznie zapisane dane','authorized_export':'Zapisany eksport'}.get(report['source'],'Nieznane')
    return '''<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>JARVIS V339 | Panel biznesowy</title><style>body{font:16px system-ui;color:#17233c;background:#f1f4f8;max-width:1180px;margin:auto;padding:20px}header,section,article{background:white;border:1px solid #d5dce5;border-radius:12px;padding:16px;margin:12px 0}article{background:#f8fafc}h1,h2,h3{margin-top:0}h3{overflow-wrap:anywhere}nav{display:flex;flex-wrap:wrap;gap:8px}a{color:#14539b;padding:8px 12px;border:1px solid #cad7e7;border-radius:8px;background:white}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:10px}.metrics div{background:#edf2f7;padding:12px;border-radius:8px;font-size:14px}.metrics strong{display:block;font-size:21px;margin-top:6px}.muted{color:#43536a;overflow-wrap:anywhere;font-size:14px}.warning{background:#fff3dc;padding:12px;border-radius:8px}.message{white-space:pre-wrap;overflow-wrap:anywhere}li{overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600}small{overflow-wrap:anywhere;display:block}</style></head><body><header><h1>JARVIS HOT WHEELS | V339</h1><p class="warning"><strong>OFFLINE • '''+e(source)+'''</strong><br>Źródło i transakcje niezweryfikowane na żywo. Żadna oferta nie jest zatwierdzonym zakupem. Monitor nieuruchomiony, alarmy niewysłane.</p><p>Migawka: '''+e(report['captured_at'])+' | Analiza: '+e(report['as_of'])+' | Wiek w chwili analizy: '+e(report['age_seconds'])+''' s</p><p>Raport historyczny, nie aktualizuje się sam. Pełna wycena nie gwarantuje sprzedaży. Nieznane auta mają zerowy przychód scenariusza.</p><div class="metrics">'''+cards+'</div><small>SHA256 migawki: '+e(report['snapshot_sha256'])+'</small></header><nav>'+nav+'</nav>'+sections+'<section id="alarms"><h2>Centrum alarmów (podgląd)</h2><p>'+alarm_info+'</p>'+alarm_rows+'</section><footer>JARVIS V339 PREVIEW PARTIAL | Tylko lokalne obliczenia.</footer></body></html>'

# V339: one command, no overwrite, output outside input paths.
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('snapshot','single-policy','collection-policy','bundles','costs','alarm-policy','now','out'):p.add_argument('--'+k,required=True)
    p.add_argument('--format',choices=('html','json'),default='html');a=p.parse_args(argv)
    def load(f):return json.loads(read_input(f))
    r=build(load(a.snapshot),load(a.single_policy),load(a.collection_policy),load(a.bundles),a.now,load(a.costs),load(a.alarm_policy))
    if a.format=='html':write_html(a.out,render(r))
    else:write_new(a.out,r)
    print(a.out)
if __name__=='__main__':main()
