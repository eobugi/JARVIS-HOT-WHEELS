"""Explicit versioned registry of verified isolated collections, no implicit latest selection."""
from pathlib import Path
from . import portfolio_sources_v87 as src
from .transfer import encoded
from .revision_json_v266 import read_revision
from .revision_paths_v265 import checked_paths
from .atomic_revision_v267 import publish_new
from .workflow import digest
from .listing_register_v77 import fields
from app.search import iso


def snapshot(specs):
    loaded=src.load(specs)
    paths=[dict(id=s['id'],**{k:str(Path(s[k]).resolve()) for k in ('receipt','batch','operations')}) for s in sorted(specs,key=lambda s:s['id'])]
    return dict(as_of=loaded[0]['report']['as_of'],specs=paths,portfolio_sha256=src.binding(loaded),bindings=[dict(id=s['id'],receipt_sha256=s['receipt_sha256'],base_sha256=s['ledger']['base_sha256'],ledger_sha256=digest(encoded(s['ledger']))) for s in loaded])


def verify(path):
    r=read_revision(path); fields(r,'schema revision parent_sha256 state remote_actions')
    if r['schema']!='jarvis-source-registry-v94' or type(r['revision']) is not int or r['revision']<1 or r['remote_actions'] is not False: raise ValueError('Invalid registry')
    from .transfer import hash_ok
    if (r['revision']==1 and r['parent_sha256'] is not None) or (r['revision']>1 and not hash_ok(r['parent_sha256'])): raise ValueError('Invalid parent binding')
    if r['state']!=snapshot(r['state']['specs']): raise ValueError('Registry sources changed')
    return r


def create(specs,out,*,confirmed=False):
    if confirmed is not True: raise ValueError('Explicit local registry confirmation required')
    r=dict(schema='jarvis-source-registry-v94',revision=1,parent_sha256=None,state=snapshot(specs),remote_actions=False)
    (out,)=checked_paths((out,),specs,writes=(0,))
    publish_new(out,r);return r


def extend(previous,specs,out,*,expected_parent_sha256,confirmed=False):
    if confirmed is not True: raise ValueError('Explicit revision confirmation required')
    prev=verify(previous); parent=digest(encoded(prev))
    if parent!=expected_parent_sha256: raise ValueError('Unexpected parent revision')
    old={s['id']:s for s in src.load(prev['state']['specs'])}; new={s['id']:s for s in src.load(specs)}
    if not old.keys()<=new.keys(): raise ValueError('Collection removal requires separate audited workflow')
    for k,a in old.items():
        b=new[k]; aa=a['ledger'];bb=b['ledger']
        if a['receipt_sha256']!=b['receipt_sha256'] or aa['base_sha256']!=bb['base_sha256'] or iso(bb['as_of'])<iso(aa['as_of']) or bb['events'][:len(aa['events'])]!=aa['events'] or any(iso(e['on'])<iso(aa['as_of']) for e in bb['events'][len(aa['events']):]): raise ValueError('Historical sources cannot be replaced or rewritten')
    state=snapshot(specs)
    _,out=checked_paths((previous,out),prev['state']['specs']+specs,writes=(1,))
    if state==prev['state']: raise ValueError('No new revision')
    r=dict(schema=prev['schema'],revision=prev['revision']+1,parent_sha256=parent,state=state,remote_actions=False)
    publish_new(out,r);return r


def verify_chain(paths):
    if not paths: raise ValueError('Missing registry chain')
    last=None
    for p in paths:
        r=verify(p)
        if last is None:
            if r['revision']!=1: raise ValueError('Chain must start at revision one')
        else:
            if r['revision']!=last['revision']+1 or r['parent_sha256']!=digest(encoded(last)): raise ValueError('Broken registry chain')
            old={s['id']:s for s in src.load(last['state']['specs'])};new={s['id']:s for s in src.load(r['state']['specs'])}
            if not old.keys()<=new.keys(): raise ValueError('Chain removed collection')
            for k,a in old.items():
                b=new[k]; aa=a['ledger'];bb=b['ledger']
                if a['receipt_sha256']!=b['receipt_sha256'] or aa['base_sha256']!=bb['base_sha256'] or iso(bb['as_of'])<iso(aa['as_of']) or bb['events'][:len(aa['events'])]!=aa['events'] or any(iso(e['on'])<iso(aa['as_of']) for e in bb['events'][len(aa['events']):]): raise ValueError('Chain rewrote history')
        last=r
    return last
