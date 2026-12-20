"""Durable intent and explicit recovery of an interrupted local V93 commit."""
import tempfile
from pathlib import Path
from copy import deepcopy
from . import source_registry_v94 as registry, event_commit_v93 as commit, operations_v86 as ops, portfolio_sources_v87 as src
from .transfer import encoded
from .workflow import digest
from .revision_paths_v265 import checked_paths
from .revision_json_v266 import read_revision
from .atomic_revision_v267 import publish_new
from .listing_register_v77 import fields

CONFIRM='CONFIRM_NEW_LOCAL_REVISION'

def _atomic_new(path, data):
    publish_new(path,data)

def _exists(p):return p.exists() or p.is_symlink()

def _check_paths(previous,revision,out,intent,specs):
    return checked_paths((previous,revision,out,intent),specs,writes=(1,2,3))

def prepare(previous,draft,preview_sha256,revision,out,intent,*,parent_sha256,confirmation=None):
    if confirmation!=CONFIRM:raise ValueError('Explicit confirmation required')
    parent=registry.verify(previous)
    if digest(encoded(parent))!=parent_sha256:raise ValueError('Wrong parent anchor')
    specs=parent['state']['specs'];p,r,o,i=_check_paths(previous,revision,out,intent,specs)
    if any(_exists(x) for x in (r,o,i)):raise FileExistsError('Destination exists')
    preview,token=commit.preview_token(specs,draft)
    if token!=preview_sha256:raise ValueError('Preview changed')
    data=dict(schema='jarvis-intent-v97',parent=str(p),parent_sha256=parent_sha256,draft=draft,preview_sha256=token,revision=str(r),registry_out=str(o),remote_actions=False)
    _atomic_new(i,data);return digest(encoded(data))

def resume(intent,*,intent_sha256,confirmation=None):
    if confirmation!=CONFIRM:raise ValueError('Explicit recovery confirmation required')
    data=read_revision(intent)
    fields(data,'schema parent parent_sha256 draft preview_sha256 revision registry_out remote_actions')
    if digest(encoded(data))!=intent_sha256 or data.get('schema')!='jarvis-intent-v97' or data.get('remote_actions') is not False:raise ValueError('Intent mismatch')
    parent=registry.verify(data['parent']);specs=parent['state']['specs']
    if digest(encoded(parent))!=data['parent_sha256']:raise ValueError('Parent changed')
    p,r,o,i=_check_paths(data['parent'],data['revision'],data['registry_out'],intent,specs)
    preview,token=commit.preview_token(specs,data['draft'])
    if token!=data['preview_sha256']:raise ValueError('Preview mismatch')
    target=next(s for s in specs if s['id']==preview['collection'])
    new_specs=deepcopy(specs);next(s for s in new_specs if s['id']==target['id'])['operations']=str(r)
    if _exists(o) and not _exists(r):raise ValueError('Registry exists without revision')
    if not _exists(r):commit.commit(specs,data['draft'],r,expected_preview_sha256=token,confirmation=CONFIRM)
    if ops.verify_export(target['receipt'],target['batch'],r)!=(preview['ledger'],preview['report']):raise ValueError('Orphan differs from confirmed preview')
    state=registry.snapshot(new_specs)
    expected=dict(schema=parent['schema'],revision=parent['revision']+1,parent_sha256=data['parent_sha256'],state=state,remote_actions=False)
    # Reuse V94's history checks on a private candidate, then publish atomically.
    if not _exists(o):
        with tempfile.TemporaryDirectory(dir=o.parent) as tmp:
            candidate=registry.extend(p,new_specs,Path(tmp)/'candidate.json',expected_parent_sha256=data['parent_sha256'],confirmed=True)
            if candidate!=expected:raise ValueError('Unexpected registry')
            _atomic_new(o,candidate)
    if registry.verify(o)!=expected:raise ValueError('Existing registry differs')
    return dict(registry=expected,intent_sha256=intent_sha256,registry_sha256=digest(encoded(expected)),remote_actions=False,production_imported=False)
