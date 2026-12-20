"""Verify a completed V71 receipt and its isolated SQLite snapshot; never open a live DB."""
import json, sqlite3, tempfile
from pathlib import Path
from dataclasses import replace
from .inventory_receipt_v71 import prepare
from .sold_evidence_v59 import validate_lot, money
from .workflow import digest
from .transfer import encoded
from app.catalog import Catalog
from app.stock import Stock

FILES=('receipt.json','session.json','stock.sqlite3','stock_readback.json')
def blob(root,name,limit=64*1024*1024):
    p=Path(root)/name
    if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=limit:raise ValueError('Missing or invalid file: '+name)
    data=p.read_bytes()
    if len(data)>limit:raise ValueError('File too large')
    return data

def verified_files(root,names):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError('Invalid export directory')
    manifest=json.loads(blob(root,'manifest.json'))
    if not isinstance(manifest,dict) or set(manifest)!=set(names):raise ValueError('Unexpected manifest')
    data={n:blob(root,n) for n in names}
    if any(digest(v)!=manifest[k] for k,v in data.items()):raise ValueError('Manifest mismatch')
    return data,manifest

def no_sidecars(root):
    if any((Path(root)/('stock.sqlite3'+s)).exists() for s in ('-wal','-shm','-journal')):raise ValueError('Live or incomplete SQLite snapshot')

def expected(session,receipt,cat):
    p=prepare(session,receipt)
    cars=[replace(c,sku=p['sku_map'][c.sku]) for c in validate_lot(session['inputs']['lot'])]
    cat.add_many(cars);stock=Stock(cat)
    rows=stock.receive(p['lot_id'],session['canonical_url'],receipt['purchased_on'],receipt['actual_purchase_eur'],receipt['actual_inbound_eur'],receipt['actual_other_eur'],list(p['sku_map'].values()))
    return p,rows

def signature(db):
    if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or db.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('SQLite integrity failure')
    schema=db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    return schema, {t:db.execute(f'SELECT * FROM {t} ORDER BY 1').fetchall() for t in ('cars','purchases','units','drafts')}

def compare_db(data,expected_db):
    # Only open a private copy of verified bytes, in read-only mode; reject unexpected schema before selecting data.
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'snapshot.sqlite3';f.write_bytes(data)
        db=sqlite3.connect(f.as_uri()+'?mode=ro&immutable=1',uri=True)
        try:
            db.execute('PRAGMA trusted_schema=OFF')
            schema=db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            if schema!=signature(expected_db)[0] or signature(db)!=signature(expected_db):raise ValueError('Stock does not match replayed receipt')
        finally:db.close()

def verify(root):
    no_sidecars(root);data,manifest=verified_files(root,FILES)
    session=json.loads(data['session.json']);p=json.loads(data['receipt.json']);rows=json.loads(data['stock_readback.json'])
    cat=Catalog(':memory:')
    try:
        exp,stock=expected(session,p['receipt'],cat)
        if p!=exp or rows!=stock:raise ValueError('Receipt replay mismatch')
        compare_db(data['stock.sqlite3'],cat.db)
    finally:cat.close()
    return dict(schema='jarvis-stock-verified-v72',receipt=p,session=session,stock=rows,manifest=manifest,snapshot_sha256=manifest['stock.sqlite3'],source_verified=False,production_imported=False)

def verify_binding(root,packet):
    if verify(root)!=packet:raise ValueError('Receipt snapshot changed')
    return packet
