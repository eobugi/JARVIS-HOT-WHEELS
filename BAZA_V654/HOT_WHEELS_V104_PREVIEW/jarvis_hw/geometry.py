"""V33: region localization evaluation, distinct from name ranking or physical counts."""
import argparse,json
from .evidence import box_valid,FLAGS
from .workflow import read_input
from .transfer import hash_ok,write_new

def iou(a,b):
    if not box_valid(a) or not box_valid(b): raise ValueError('Invalid box')
    inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    area=lambda x:(x[2]-x[0])*(x[3]-x[1])
    return inter/(area(a)+area(b)-inter)
def checked(rows):
    if not isinstance(rows,list) or len(rows)>500: raise ValueError('Region limit')
    ids=set()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'] or r['id'] in ids or not box_valid(r.get('box')):raise ValueError('Invalid region')
        ids.add(r['id'])
    return sorted(rows,key=lambda r:r['id'])

def evaluate_regions(proposals,reference,threshold=.5):
    if not hash_ok(proposals.get('source_sha256')) or proposals['source_sha256']!=reference.get('source_sha256'):raise ValueError('Different photo')
    if reference.get('kind') not in ('development','synthetic','independent_unverified','historical_provisional'):raise ValueError('Reference provenance required')
    if proposals.get('region_kind')!='package_proposal' or reference.get('region_kind')!='package_reference':raise ValueError('Text regions are not package proposals')
    if type(threshold) not in (int,float) or not 0<threshold<=1:raise ValueError('Invalid IoU threshold')
    p,r=checked(proposals['regions']),checked(reference['regions']);edges={}
    for a in p:
        links=[(iou(a['box'],b['box']),b['id']) for b in r]
        edges[a['id']]=sorted(((s,k) for s,k in links if s>=threshold),key=lambda q:(-q[0],q[1]))
    # Maximum cardinality bipartite matching, deterministic preference by overlap.
    # Not a maximum-total-IoU optimizer; IoU reported for the actual chosen pairs.
    matched={}
    def augment(pid,seen):
        for score,rid in edges[pid]:
            if rid in seen:continue
            seen.add(rid)
            if rid not in matched or augment(matched[rid][0],seen):
                matched[rid]=(pid,score);return True
        return False
    for a in sorted(p,key=lambda a:(len(edges[a['id']]),a['id'])):augment(a['id'],set())
    pairs=[{'proposal_id':v[0],'reference_id':k,'iou':v[1]} for k,v in sorted(matched.items())];n=len(pairs)
    div=lambda a,b:a/b if b else None
    return {'kind':reference['kind'],'independence_verified':False,'source_sha256':reference['source_sha256'],'threshold':threshold,'matched':n,'proposal_regions':len(p),'reference_regions':len(r),'precision':div(n,len(p)),'recall':div(n,len(r)),'mean_matched_iou':div(sum(x['iou'] for x in pairs),n),'pairs':pairs,'unmatched_proposals':sorted({x['id'] for x in p}-{x['proposal_id'] for x in pairs}),'unmatched_reference':sorted({x['id'] for x in r}-set(matched)),**FLAGS}

def historical_reference(cases):
    # TEST78 uses normalized integer coordinates 0..1000, not image pixels.
    result=[];seen=set()
    for case in cases:
        h=case['sha256']
        if not hash_ok(h) or h in seen:raise ValueError('Invalid source hash')
        seen.add(h);rows=[];layout=[]
        for row in case['rows']:
            b=row['box']
            if not isinstance(b,list) or len(b)!=4 or any(type(x) is not int or not 0<=x<=1000 for x in b):raise ValueError('Invalid TEST78 box')
            layout.append('box;'+';'.join(map(str,b)))
            rows.append({'id':row['id'],'box':[x/1000 for x in b],'expected':row['expected']})
        if '\n'.join(layout)!=case['layout'].strip():raise ValueError('TEST78 layout mismatch')
        checked(rows);result.append({'source_sha256':h,'kind':'historical_provisional','region_kind':'package_reference','regions':rows,'photo_available':False,'independence_verified':False})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('convert-test78');a.add_argument('reference');a.add_argument('--out',required=True)
    a=s.add_parser('evaluate');a.add_argument('proposals');a.add_argument('reference');a.add_argument('--threshold',type=float,default=.5);a.add_argument('--out',required=True)
    a=p.parse_args();ref=json.loads(read_input(a.reference));out=historical_reference(ref) if a.cmd=='convert-test78' else evaluate_regions(json.loads(read_input(a.proposals)),ref,a.threshold);write_new(a.out,out)
if __name__=='__main__':main()
