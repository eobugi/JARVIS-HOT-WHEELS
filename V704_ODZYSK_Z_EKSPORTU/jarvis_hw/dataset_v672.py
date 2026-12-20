"""Load reviewed local datasets and report readiness without running recognition."""
from hashlib import sha256
from .dataset_v670 import parse
from .dataset_v671 import read_local,image
from .evaluation_v656 import prepare
from .evaluation_v657 import labels
from .evaluation_v661 import support
from .evaluation_v660 import audit
from .evaluation_v665 import audit_references
from .evaluation_v668 import seal


def load(root,manifest='dataset.json'):
    raw=read_local(root,manifest,1_000_000); spec=parse(raw)
    a,b,refs=[],[],[]; images={}; total=0; pixels=0
    def load_image(row,key):
        nonlocal total,pixels
        data,n=image(root,row['file'],row[key]); total+=len(data); pixels+=n
        if total>100_000_000 or pixels>96_000_000: raise ValueError('aggregate dataset limit')
        return data
    for split,target in (('calibration',a),('holdout',b)):
        for row in spec[split]:
            if row['id'] in images: raise ValueError('duplicate case id')
            images[row['id']]=load_image(row,'source_sha256'); target.append({k:v for k,v in row.items() if k!='file'})
    for row in spec['references']:
        refs.append(dict({k:v for k,v in row.items() if k!='file'},image=load_image(row,'sha256')))
    a,b,refs=prepare(a,b,images,refs); labels(a+b,refs)
    return dict(calibration=a,holdout=b,images=images,refs=refs,thresholds=spec['thresholds'],policy=spec['policy'],manifest_sha256=sha256(raw).hexdigest())


def readiness(data):
    a,b,refs=(data[k] for k in ('calibration','holdout','refs')); p=data['policy']
    n=len(a)+len(b); pairs=n*(n-1)//2+n*len(refs)+len(refs)*(len(refs)-1)//2
    limit=p.get('max_comparisons',1_000_000); distance=p.get('distance',4)
    if pairs*144>limit: raise ValueError('combined comparison limit')
    ready=support(a,b,min_cases_per_class=p.get('min_cases_per_class',2),min_collections_per_class=p.get('min_collections_per_class',2))
    overlap=audit(a,b,data['images'],refs,distance=distance,max_comparisons=limit)
    bank=audit_references(refs,distance=distance,max_comparisons=limit)
    return seal(dict(version='V672',manifest_sha256=data['manifest_sha256'],support=ready,audit=overlap,reference_audit=bank,ready=ready['ready'] and not overlap['review_required'] and not bank['review_required'],recognition_executed=False,accuracy_verified=False,independence_verified=False,production_change=False))
