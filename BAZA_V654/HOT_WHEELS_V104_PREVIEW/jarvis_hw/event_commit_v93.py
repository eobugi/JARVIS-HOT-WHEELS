"""Persist an explicitly confirmed V90 preview as an append-only V86 revision."""
from copy import deepcopy
from pathlib import Path
from . import portfolio_sources_v87 as src, portfolio_event_v90 as event, operations_v86 as ops
from .transfer import encoded, write_new
from .workflow import digest
from .revision_paths_v265 import checked_paths


def preview_token(specs,draft):
    proposed=event.preview(specs,draft,confirmation='CONFIRM_LOCAL_REPLAY')
    return proposed,digest(encoded(proposed))


def commit(specs,draft,out,*,expected_preview_sha256,confirmation=None):
    if confirmation!='CONFIRM_NEW_LOCAL_REVISION': raise ValueError('Explicit commit confirmation required')
    proposed,token=preview_token(specs,draft)
    if token!=expected_preview_sha256: raise ValueError('Preview changed or wrong confirmation token')
    before=src.load(specs); before_hash=src.binding(before)
    if before_hash!=draft['portfolio_sha256']: raise ValueError('Source changed')
    target=next(s for s in specs if s['id']==proposed['collection'])
    (dest,)=checked_paths((out,),specs,writes=(0,))
    if dest.exists():raise FileExistsError(dest)
    report=ops.extend(target['receipt'],target['batch'],target['operations'],proposed['ledger'],dest)
    if report!=proposed['report'] or ops.verify_export(target['receipt'],target['batch'],dest)!=(proposed['ledger'],report): raise ValueError('Commit differs from confirmed preview')
    if src.binding(src.load(specs))!=before_hash: raise ValueError('Prior source changed; do not activate revision')
    new_specs=deepcopy(specs)
    next(s for s in new_specs if s['id']==target['id'])['operations']=str(dest)
    after=src.load(new_specs)
    return dict(schema='jarvis-event-commit-v93',previous_portfolio_sha256=before_hash,portfolio_sha256=src.binding(after),preview_sha256=token,collection=target['id'],specs=new_specs,report=report,remote_actions=False,production_imported=False)
