"""Conservative cross-engine reconciliation. Original observations are immutable."""
from collections import defaultdict,Counter
from .targeted_import_v115 import import_results
from .evidence import FLAGS,validate_observations
from .rank import tokens
from .geometry import iou
from .workflow import digest
from .transfer import encoded


def reconcile(scan,p,rows,receipt):
    if receipt!=import_results(scan,p,rows,receipt['engine']):raise ValueError('Receipt mismatch')
    originals=validate_observations(scan);index=defaultdict(list);added=[];audit=[]
    textkey=lambda x:tuple(tokens(x['text']))
    for i,o in enumerate(originals):index[textkey(o)].append((f'O{i+1:05d}',o))
    # Confidence is engine-specific. Fixed experimental admission floor, never boost existing confidence.
    for x in sorted(receipt['accepted'],key=lambda x:(-x['confidence'],x['file'],x['index'])):
        k=textkey(x);reason=None;match=None
        if len(''.join(k))<6 or len(k)>32:reason='short_or_empty'
        elif x['confidence']<.5:reason='below_experimental_floor'
        else:
            matches=[(id,iou(o['box'],x['box'])) for id,o in index[k] if iou(o['box'],x['box'])>=.5]
            if matches:match=max(matches,key=lambda z:(z[1],z[0]))[0];reason='correlated_duplicate'
        if reason:audit.append(dict(file=x['file'],index=x['index'],decision=reason,matched=match));continue
        o={k:x[k] for k in ('text','confidence','box','tile')};id=f'O{len(originals)+len(added)+1:05d}';added.append(o);index[k].append((id,o));audit.append(dict(file=x['file'],index=x['index'],decision='experimental_add',matched=id))
    merged=dict(scan,observations=originals+added);validate_observations(merged)
    return merged,dict(schema='jarvis-cross-engine-v117',source_sha256=scan['source_sha256'],original_scan_sha256=digest(encoded(scan)),receipt_sha256=digest(encoded(receipt)),merged_scan_sha256=digest(encoded(merged)),originals=len(originals),added=len(added),counts=dict(Counter(x['decision'] for x in audit)),audit=audit,confidence_calibrated=False,automatic_promotion=False,**FLAGS)
