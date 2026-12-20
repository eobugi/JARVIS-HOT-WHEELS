"""Stage human-confirmed references; verify photos and audit overlap before staging."""
import json
from io import BytesIO
from PIL import Image
from hashlib import sha256
from .dataset_v670 import parse
from .dataset_v671 import read_local,image
from .dataset_v672 import load
from .dataset_v692 import prepare,decisions
from .evaluation_v660 import audit
from .evaluation_v665 import audit_references
from .evaluation_v668 import seal


def stage(root,manifest,candidates,answers):
    raw=read_local(root,manifest,1_000_000); spec=parse(raw); digest=sha256(raw).hexdigest()
    queue=prepare(root,spec,digest,candidates)
    accepted=decisions(queue,answers)
    if len(spec['references'])+len(accepted)>64: raise ValueError('reference bank limit')
    data=load(root,manifest)
    if data['manifest_sha256']!=digest: raise ValueError('manifest changed')
    refs=list(data['refs']); originals=[r['image'] for r in refs]+list(data['images'].values()); total=sum(map(len,originals)); pixels=0
    for original in originals:
        with Image.open(BytesIO(original)) as im: pixels+=im.width*im.height
    # Candidate bytes are verified again at staging; current reference/query bytes were checked by load.
    for r in accepted:
        img,n=image(root,r['file'],r['sha256']); total+=len(img); pixels+=n
        if total>100_000_000 or pixels>96_000_000: raise ValueError('staging aggregate limit')
        refs.append(dict(r,image=img))
    p=spec['policy']; dist=p.get('distance',4); budget=p.get('max_comparisons',1_000_000)
    n=len(data['calibration'])+len(data['holdout']); m=len(refs)
    if (n*(n-1)//2+n*m+m*(m-1)//2)*144>budget: raise ValueError('combined comparison limit')
    overlap=audit(data['calibration'],data['holdout'],data['images'],refs,distance=dist,max_comparisons=budget)
    bank=audit_references(refs,distance=dist,max_comparisons=budget)
    ready=bool(accepted) and not overlap['review_required'] and not bank['review_required']
    return seal(dict(version='V693',manifest_sha256=digest,queue_sha256=queue['sha256'],review_sha256=sha256(json.dumps(answers,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest(),accepted_count=len(accepted),candidate_references=accepted if ready else [],overlap=overlap,reference_audit=bank,status='staged_for_manual_import' if ready else 'blocked',production_change=False,identity_verified=False,independence_verified=False,new_independent_holdout_required=True))
