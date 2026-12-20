"""External inventory reference detects deletion of entire linked groups; no signature."""
from pathlib import Path
from .analysis_history_v166 import index
from .monitor_config_v140 import private_dir
from .transfer import encoded,hash_ok,write_new
from .workflow import digest
SCHEMA='jarvis-catalog-inventory-v172'

def inventory(root):
    data=index(root)
    if not data['ok']:raise ValueError('Cannot seal incomplete catalog')
    snapshots=sorted(s['snapshot'] for g in data['groups'] for s in g['snapshots'])
    bundles=sorted(a['bundle'] for g in data['groups'] for s in g['snapshots'] for a in s['analyses'])
    if len(snapshots)!=data['verified_snapshots'] or len(bundles)!=data['verified_bundles']:raise ValueError('Count mismatch')
    payload=dict(schema=SCHEMA,snapshots=snapshots,bundles=bundles)
    return dict(payload,sha256=digest(encoded(payload)))

def verify(reference):
    if not isinstance(reference,dict) or set(reference)!={'schema','snapshots','bundles','sha256'} or reference['schema']!=SCHEMA:raise ValueError('Reference schema')
    for k in ('snapshots','bundles'):
        v=reference[k]
        if not isinstance(v,list) or not all(hash_ok(x) for x in v) or v!=sorted(set(v)):raise ValueError('Reference identifiers')
    if reference['sha256']!=digest(encoded({k:v for k,v in reference.items() if k!='sha256'})):raise ValueError('Reference checksum')
    return reference

def seal(root,path,*,approved=False):
    if approved is not True:raise ValueError('Explicit approval required')
    p=Path(path);private_dir(p.parent)
    if p.parent.resolve()==Path(root).resolve():raise ValueError('Keep reference outside repository')
    ref=inventory(root);write_new(p,ref);return ref

def audit(root,reference):
    old=verify(reference);current=inventory(root)
    result={}
    for k in ('snapshots','bundles'):
        result['missing_'+k]=sorted(set(old[k])-set(current[k]));result['added_'+k]=sorted(set(current[k])-set(old[k]))
    return dict(result,ok=not any(result['missing_'+k] for k in ('snapshots','bundles')),exact=old==current,reference_sha256=old['sha256'],current_sha256=current['sha256'],live_actions=False)
