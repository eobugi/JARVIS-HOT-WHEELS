"""V39: actual replay batch, separate package detection and oracle-box name metrics."""
import argparse,json
from collections import defaultdict
from . import dataset,packages,geometry
from .evidence import FLAGS,manual_regions,report,validate_observations
from .evaluate import evaluate
from .rank import Catalog
from .workflow import read_saved,read_input,digest
from .transfer import write_new

def ratio(n,d):return n/d if d else None

def run(registry,catalog,threshold=.5):
    registry=dataset.verify(registry); cat=Catalog(catalog); ch=digest(read_input(catalog)); cases=[]; buckets=defaultdict(list)
    for e in registry['entries']:
        scan,blob,_,hashes,_=read_saved(e['scan']); rb=read_input(e['reference']);ref=json.loads(rb)
        if hashes['scan.json']!=e['scan_sha256'] or scan['source_sha256']!=e['photo_sha256'] or digest(rb)!=e['reference_sha256']:raise ValueError('Dataset changed during replay')
        prop=packages.propose(blob); loc=geometry.evaluate_regions(prop,ref,threshold)
        # Reference boxes are supplied by human, so name score is conditional, NOT end-to-end.
        if ref['regions']:groups,unassigned=manual_regions(scan,ref)
        else:groups,unassigned=[],[dict(o,id=f"O{i+1:05d}",reason="outside") for i,o in enumerate(validate_observations(scan))]
        r=report(cat,scan,groups,unassigned,'manual_regions'); names=evaluate(r,dict(source_sha256=e['photo_sha256'],kind=e['kind'],rows=[{'id':x['id'],'expected':x['expected']} for x in ref['regions']]))
        # Separately score end-to-end on automatically proposed regions matched to reference boxes.
        pr=packages.to_review_regions(prop)
        pg,pu=manual_regions(scan,pr) if pr['regions'] else ([],[])
        predicted=report(cat,scan,pg,pu,'manual_regions'); by={x['id']:x for x in predicted['rows']}; matches={p['reference_id']:p['proposal_id'] for p in loc['pairs']}
        endrows=[]
        for rr in ref['regions']:
            row=by.get(matches.get(rr['id']),{}); endrows.append(dict(id=rr['id'],candidates=row.get('candidates',[]),status=row.get('status','no_candidate')))
        end=evaluate(dict(source_sha256=e['photo_sha256'],rows=endrows),dict(source_sha256=e['photo_sha256'],kind=e['kind'],rows=[{'id':x['id'],'expected':x['expected']} for x in ref['regions']]))
        # Extra unmatched proposals are reported separately, never counted as true positives.
        extras=sum(by[p]['status']=='manual_review' for p in loc['unmatched_proposals'])
        case=dict(photo_sha256=e['photo_sha256'],kind=e['kind'],localization=loc,reference_box_names=names,end_to_end_names=end,unmatched_name_proposals=extras,unassigned_reference_ocr=len(unassigned),detector_status=prop['status']);cases.append(case);buckets[e['kind']].append(case)
    summary={}
    for kind,cs in buckets.items():
        l=[c['localization'] for c in cs];m=sum(x['matched'] for x in l);p=sum(x['proposal_regions'] for x in l);r=sum(x['reference_regions'] for x in l)
        group=dict(photos=len(cs),localization=dict(matched=m,proposed=p,reference=r,precision=ratio(m,p),recall=ratio(m,r)))
        for field in ('reference_box_names','end_to_end_names'):
            ns=[c[field] for c in cs];k=sum(x['reference_known'] for x in ns);correct=sum(x['correct_proposals'] for x in ns);pr=sum(x['proposals'] for x in ns);top3=sum(sum(d['top3_hit'] is True for d in x['details']) for x in ns)
            group[field]=dict(known=k,proposals_on_known=pr,correct=correct,precision_on_known=ratio(correct,pr),recall=ratio(correct,k),top3_recall=ratio(top3,k),unknown=sum(x['reference_unknown'] for x in ns),unknown_reference_proposals=sum(x['unknown_reference_proposals'] for x in ns))
        group['unmatched_name_proposals']=sum(c['unmatched_name_proposals'] for c in cs);summary[kind]=group
    return dict(schema='jarvis-benchmark-v39',catalog_sha256=ch,threshold=threshold,native_ocr_executed=False,independence_verified=False,summary_by_kind=summary,cases=cases,**FLAGS)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('registry');p.add_argument('--catalog',required=True);p.add_argument('--threshold',type=float,default=.5);p.add_argument('--out',required=True);a=p.parse_args();write_new(a.out,run(json.loads(read_input(a.registry)),a.catalog,a.threshold))
if __name__=='__main__':main()
