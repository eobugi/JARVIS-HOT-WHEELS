"""Portable manual listing package with local photos, no eBay upload or publication."""
import argparse,json,html
from pathlib import Path
from . import stock_verify_v72,item_review_v73,sku_pricing_v74,draft_batch_v75
from .transfer import write_new
from .workflow import digest,read_input

def export(root,batch,out,*,confirmed=False):
    if confirmed is not True:raise ValueError('Explicit local handoff required')
    drafts,pricing,names,data,source_manifest=draft_batch_v75.verify_batch(root,batch)
    folder=Path(out);folder.mkdir(mode=0o700)
    rows=[];prices={r['sku']:r for r in pricing['rows']}
    for d in drafts['rows']:
        sku=d['sku'];files=[]
        for n,e in names[sku]:
            with (folder/n).open('xb') as f:f.write(data[n])
            files.append(dict(file=n,sha256=e['sha256']))
        # No absolute paths in portable handoff; no upload credentials or policy defaults.
        rows.append(dict(d,photos=files,pricing=prices[sku]))
    result=dict(schema='jarvis-manual-listings-v76',rows=rows,pending=drafts['unpriced_or_unreviewed'],source_manifest=source_manifest,publication_state='NOT_PUBLISHED',publish_permitted=False,production_imported=False)
    write_new(folder/'listings.json',result)
    esc=lambda s:html.escape(str(s),quote=True)
    page=['<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Lokale Angebotsentwürfe</title><style>body{font:16px system-ui;max-width:900px;margin:2rem auto;padding:1rem}article{border-top:1px solid #999;padding:1rem 0}img{max-width:180px;max-height:200px}pre{white-space:pre-wrap} .warn{font-weight:bold}</style><h1>Lokale Angebotsentwürfe</h1><p class="warn">Nicht veröffentlicht. Preise und Zustand manuell prüfen. Fehlende eBay-Felder sind offen.</p>']
    for r in rows:
        page.append(f'<article><h2>{esc(r["title"])}</h2><p>SKU: {esc(r["sku"])} · {esc(r["price_eur"])} EUR</p><pre>{esc(r["description"])}</pre>')
        page.extend(f'<img src="{esc(p["file"])}" alt="Produktfoto">' for p in r['photos'])
        page.append(f'<p>Modellierter Gewinn vor Steuern: {esc(r["pricing"]["forecast_profit_eur"])} EUR; Ziel erreicht: {"ja" if r["pricing"]["target_met"] else "nein"}</p><p>Offen: {esc(", ".join(r["missing_for_ebay"]))}</p></article>')
    page.append(f'<p>Noch nicht vorbereitet: {len(result["pending"])}</p></html>')
    with (folder/'review.html').open('x',encoding='utf-8') as f:f.write('\n'.join(page))
    manifest={p.name:digest(p.read_bytes()) for p in folder.iterdir()}
    write_new(folder/'manifest.json',manifest)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('verify','review','price','draft','handoff'):
        s=subs.add_parser(cmd);s.add_argument('receipt');s.add_argument('--out',required=True)
        if cmd in ('review','price'):s.add_argument('--decisions',required=True)
        if cmd in ('price','draft'):s.add_argument('--review',required=True)
        if cmd=='draft':s.add_argument('--pricing',required=True)
        if cmd=='handoff':s.add_argument('--batch',required=True)
        if cmd in ('draft','handoff'):s.add_argument('--confirmed-local',action='store_true')
    a=p.parse_args();load=lambda x:json.loads(read_input(x))
    if a.cmd=='verify':r=stock_verify_v72.verify(a.receipt)
    elif a.cmd=='review':r=item_review_v73.prepare(a.receipt,load(a.decisions))
    elif a.cmd=='price':r=sku_pricing_v74.prepare(a.receipt,load(a.review),load(a.decisions))
    elif a.cmd=='draft':draft_batch_v75.export(a.receipt,load(a.review),load(a.pricing),a.out,confirmed=a.confirmed_local);return
    else:export(a.receipt,a.batch,a.out,confirmed=a.confirmed_local);return
    write_new(a.out,r)
if __name__=='__main__':main()
