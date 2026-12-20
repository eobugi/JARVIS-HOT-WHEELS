"""Audit a relocated V92 copy against a historically anchored V94 registry."""
import json
from pathlib import Path
from copy import deepcopy
from . import portable_sources_v92 as portable, source_registry_v94 as registry, operations_v86 as ops, draft_batch_v75 as batch
from .stock_verify_v72 import verify
from .transfer import encoded,hash_ok
from .workflow import digest,read_input

def audit(previous,collection,package,restored,*,parent_sha256,package_sha256):
    # Historical registry can be read after original paths disappear; external hash is mandatory.
    reg=json.loads(read_input(previous))
    if not hash_ok(package_sha256) or not hash_ok(parent_sha256) or digest(encoded(reg))!=parent_sha256 or reg.get('schema')!='jarvis-source-registry-v94' or reg.get('remote_actions') is not False:raise ValueError('Historical registry anchor mismatch')
    matches=[b for b in reg['state']['bindings'] if b['id']==collection]
    if len(matches)!=1:raise ValueError('Collection absent or duplicated')
    binding=matches[0]
    meta,anchor,rev,pricing,ledger,report=portable.inspect(package,expected_sha256=package_sha256)
    if Path(restored).is_symlink():raise ValueError('Symlink restored root')
    root=Path(restored).resolve();proof=json.loads(read_input(root/'restore.json'));spec=proof['spec']
    if meta['id']!=collection or spec['id']!=collection or proof['package_sha256']!=anchor:raise ValueError('Wrong collection or package')
    if any(Path(spec[k]).is_symlink() or Path(spec[k]).resolve()!=root/k for k in ('receipt','batch','operations')):raise ValueError('Restore path mismatch')
    from .portfolio_sources_v87 import load
    captured=verify(Path(package)/'receipt');actual=load([spec])[0]
    if actual['receipt_sha256']!=binding['receipt_sha256'] or verify(root/'receipt')!=captured or ledger['base_sha256']!=binding['base_sha256'] or digest(encoded(ledger))!=binding['ledger_sha256']:raise ValueError('Capture does not match historical registry')
    paths={k:str(root/'photos'/n) for k,n in meta['photo_map'].items()}
    new,actual_report=ops.verify_export(spec['receipt'],spec['batch'],spec['operations']);expected=deepcopy(ledger);expected['base_sha256']=new['base_sha256']
    for e in expected['events']:
        if e['type']=='relist_review':
            for ph in e['photos']:ph['path']=paths[ph['path']]
    if new!=expected or proof['original_ledger_sha256']!=digest(encoded(ledger)) or proof['restored_ledger_sha256']!=digest(encoded(new)):raise ValueError('Restored ledger mismatch')
    restored_batch=batch.verify_batch(root/'receipt',root/'batch')
    expected_review=deepcopy(rev)
    for row in expected_review['input']['rows']:row['photos']=[paths[p] for p in row['photos']]
    expected_review=portable._relocate_report(expected_review,paths)
    actual_review=json.loads(restored_batch[3]['review.json'])
    if expected_review!=actual_review:raise ValueError('Review mismatch')
    expected_pricing=deepcopy(pricing);expected_pricing['review_sha256']=digest(encoded(actual_review));expected_pricing['input']['review_sha256']=expected_pricing['review_sha256']
    if restored_batch[1]!=expected_pricing:raise ValueError('Pricing mismatch')
    old_drafts=portable._json(Path(package)/'batch','drafts.json')
    batch_paths={str(Path(meta['original_batch'])/n):str(root/'batch'/n) for entries in restored_batch[2].values() for n,e in entries}
    if restored_batch[0]!=portable._relocate_report(old_drafts,batch_paths):raise ValueError('Draft mismatch')
    expected_report=portable._relocate_report(report,portable._report_paths(ledger,report,paths,batch_paths));expected_report.update(base_sha256=new['base_sha256'],ledger_sha256=digest(encoded(new)))
    if expected_report!=actual_report:raise ValueError('Report mismatch')
    return dict(schema='jarvis-lineage-v98',collection=collection,historical_registry_sha256=parent_sha256,package_sha256=anchor,original_ledger_sha256=digest(encoded(ledger)),restored_ledger_sha256=digest(encoded(new)),spec=spec,history_preserved=True,activated=False,source_authenticated=False)
