"""V42 reference validation and V45 fixed-label comparison, development only."""
from .evidence import box_valid, FLAGS
from .rank import key
from .workflow import digest
from PIL import Image,ImageOps
import io

def validate(ref,scan,photo):
    if ref.get('schema')!='jarvis-label-reference-v42' or ref.get('kind')!='development' or ref.get('source_sha256')!=scan['source_sha256'] or ref.get('photo_sha256')!=digest(photo):raise ValueError('Reference provenance mismatch')
    with Image.open(io.BytesIO(photo)) as im:
        if ImageOps.exif_transpose(im).size!=(scan['width'],scan['height']):raise ValueError('Photo dimensions mismatch')
    if (ref['width'],ref['height'])!=(scan['width'],scan['height']):raise ValueError('Reference dimensions mismatch')
    rows=ref['rows'];ids=set()
    for r in rows:
        if not isinstance(r['id'],str) or r['id'] in ids or not box_valid(r['box']) or not isinstance(r['expected'],str) or not r['expected'].strip():raise ValueError('Invalid reference row')
        ids.add(r['id'])
    return ref

def compare(report,ref,cat):
    if report['source_sha256']!=ref['source_sha256']:raise ValueError('Different photo')
    # Match each textual cluster to at most one label strip using center point.
    grouped={r['id']:[] for r in ref['rows']}; unmatched=[]
    for row in report['rows']:
        l,t,r,b=row['box'];x=(l+r)/2;y=(t+b)/2
        matches=[a['id'] for a in ref['rows'] if a['box'][0]<=x<=a['box'][2] and a['box'][1]<=y<=a['box'][3]]
        if len(matches)==1:grouped[matches[0]].append(row)
        else:unmatched.append(row['id'])
    out=[]
    for a in ref['rows']:
        expected=a['expected']; item=cat.names.get(key(expected));scope='eligible' if item and item['eligible'] else 'excluded' if item else 'unknown'; rows=grouped[a['id']]; best={}
        for r in rows:
            for c in r['candidates'] if scope!='excluded' else r['excluded_scope']:
                k=key(c['name']);best[k]=max(best.get(k,(0,'')),(c['score'],c['name']))
        names=[n for _,n in sorted(best.values(),key=lambda x:(-x[0],x[1]))]; hit=lambda ns:any(key(n)==key(expected) for n in ns)
        out.append(dict(id=a['id'],expected=expected,scope=scope,regions=[r['id'] for r in rows],top1=names[0] if names else None,top3=names[:3],top1_hit=hit(names[:1]),top3_hit=hit(names[:3])))
    summary={}
    for scope in ('eligible','excluded','unknown'):
        rows=[r for r in out if r['scope']==scope];summary[scope]=dict(labels=len(rows),with_regions=sum(bool(r['regions']) for r in rows),with_candidates=sum(bool(r['top1']) for r in rows),top1=sum(r['top1_hit'] for r in rows),top3=sum(r['top3_hit'] for r in rows))
    return dict(kind='development',independence_verified=False,summary=summary,details=out,unmatched_regions=unmatched,**FLAGS)
