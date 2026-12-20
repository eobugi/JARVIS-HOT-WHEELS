"""Prepare manual review tasks for new independent whole-image reference candidates."""
from hashlib import sha256
from .dataset_v670 import _fields,_hash,_text
from .dataset_v671 import image
from .evaluation_v668 import seal

FIELDS={'id','file','sha256','collection_id','source','suggested_variant'}


def prepare(root,spec,manifest_sha,candidates):
    if not _hash(manifest_sha) or not isinstance(candidates,list) or not 1<=len(candidates)<=64:
        raise ValueError('invalid intake')
    reserved=spec['calibration']+spec['holdout']+spec['references']
    groups={r['collection_id'] for r in reserved}
    hashes={r[k] for r in reserved for k in ('sha256','parent_sha256','source_sha256') if k in r}
    ids=set(); files=set(); new=[]; total=pixels=0
    for r in candidates:
        _fields(r,FIELDS)
        if not all(_text(r[k]) for k in FIELDS-{'sha256','suggested_variant'}) or not _hash(r['sha256']) or (r['suggested_variant'] is not None and not _text(r['suggested_variant'])):
            raise ValueError('invalid candidate fields')
        if r['id'] in ids or r['file'] in files or r['sha256'] in hashes or r['collection_id'] in groups:
            raise ValueError('duplicate or reserved candidate source')
        raw,n=image(root,r['file'],r['sha256']); total+=len(raw); pixels+=n
        if total>100_000_000 or pixels>96_000_000: raise ValueError('intake aggregate limit')
        ids.add(r['id']); files.add(r['file']); hashes.add(r['sha256']); new.append(dict(r))
    return seal(dict(version='V692',manifest_sha256=manifest_sha,candidates=sorted(new,key=lambda r:r['id']),manual_confirmation_required=True,identity_verified=False,production_change=False))


def decisions(queue,answers):
    rows=queue['report']['candidates']; by_id={r['id']:r for r in rows}
    _fields(answers,{'queue_sha256','decisions'})
    if answers['queue_sha256']!=queue['sha256'] or not isinstance(answers['decisions'],list) or len(answers['decisions'])!=len(rows): raise ValueError('review queue mismatch or incomplete review')
    seen=set(); accepted=[]
    for d in answers['decisions']:
        _fields(d,{'id','sha256','decision','variant','reviewer','evidence','single_object'})
        if not _text(d['id']) or d['id'] not in by_id or d['id'] in seen: raise ValueError('unknown or duplicate decision')
        r=by_id[d['id']]; seen.add(d['id'])
        if d['sha256']!=r['sha256'] or not _text(d['reviewer']) or not _text(d['evidence']) or type(d['single_object']) is not bool: raise ValueError('invalid review evidence')
        if d['decision']=='accept':
            if not _text(d['variant']) or d['single_object'] is not True: raise ValueError('confirmed single object required')
            accepted.append(dict(file=r['file'],sha256=r['sha256'],parent_sha256=r['sha256'],collection_id=r['collection_id'],source=r['source'],variant=d['variant'],reviewed=True))
        elif d['decision'] in ('reject','defer'):
            if d['variant'] is not None: raise ValueError('unconfirmed label')
        else: raise ValueError('unknown review decision')
    return sorted(accepted,key=lambda r:r['file'])
