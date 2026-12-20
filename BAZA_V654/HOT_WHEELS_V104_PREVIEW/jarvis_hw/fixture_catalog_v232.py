"""Round-trip verification and controlled fault injection in temporary fixture only."""
import csv,tempfile
from pathlib import Path
from .fixture_auction_v230 import create_snapshot
from .fixture_valuation_v231 import bundles,check
from . import analysis_store_v165 as store,catalog_inventory_v172 as inventory,catalog_search_v170 as search,catalog_export_v171 as export,catalog_panel_v173 as panel


def rehearse():
    with tempfile.TemporaryDirectory(prefix='jarvis-catalog-fixture-') as td:
        d=Path(td);capture=d/'capture';repo=d/'repo';capture.mkdir(mode=0o700);repo.mkdir(mode=0o700)
        s=create_snapshot(capture);a,b,c=bundles(s);numbers=check(a,b,c)
        keys=[store.register(repo,v) for v in (a,b,c)]
        if len({k['snapshot'] for k in keys})!=1 or len({k['bundle'] for k in keys})!=3:raise ValueError('Catalog identity')
        for k,v in zip(keys,(a,b,c)):
            if store.load(repo,'bundle',k['bundle'])!=v:raise ValueError('Round trip')
        if store.register(repo,b)!=keys[1]:raise ValueError('Duplicate handling')
        ref=inventory.inventory(repo)
        if not inventory.audit(repo,ref)['exact']:raise ValueError('Catalog integrity')
        r=search.search(repo,mode='fixture',coverage='partial',max_total_cents=4500)
        if not r['ok'] or r['matched']!=1 or r['verified_bundles']!=3 or r['rows'][0]['best_priced']!=2:raise ValueError('Catalog filter')
        if search.search(repo,mode='authorized_read')['matched']!=0:raise ValueError('Fixture leaked')
        out=d/'report.csv';export.export(repo,out,consent=True)
        with out.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f,delimiter=';'))
        if len(rows)!=1 or rows[0]['tryb']!='fixture' or rows[0]['suma_cent']!='4500' or rows[0]['najwiecej_wycenionych']!='2':raise ValueError('CSV mismatch')
        html=panel.render(repo)
        if 'DANE TESTOWE' not in html or '<script' in html or "default-src 'none'" not in html:raise ValueError('Report boundary')
        # Remove one verified record in a disposable repo; then restore it before corruption test.
        record=repo/f'bundle_{keys[1]["bundle"]}.json';raw=record.read_bytes();record.unlink()
        audit=inventory.audit(repo,ref)
        if audit['ok'] or audit['missing_bundles']!=[keys[1]['bundle']]:raise ValueError('Missing record undetected')
        store.put(repo,'bundle',b)
        if not inventory.audit(repo,ref)['exact']:raise ValueError('Restore mismatch')
        record.write_bytes(b'{}')
        blocked=d/'blocked.csv'
        try:export.export(repo,blocked,consent=True)
        except ValueError:pass
        else:raise ValueError('Corrupt export allowed')
        if blocked.exists():raise ValueError('Partial export')
        return dict(numbers,snapshots=1,bundles=3,missing_detected=True,corrupt_export_blocked=True,simulation=True,live_actions=False)
