"""Score raw top-k and gated review suggestions against sealed reference geometry."""
from .rank import key
from .abstention_v202 import decisions
from .evidence import FLAGS

COUNTS=('eligible_labels','excluded_labels','out_of_catalog_labels','unknown_labels',
        'eligible_top1','eligible_top3','eligible_suggested','eligible_correct_suggestion',
        'eligible_wrong_suggestion','eligible_abstained','excluded_suggested',
        'out_of_catalog_suggested','unknown_suggested','unmatched_regions',
        'unmatched_suggested','ambiguous_labels','ambiguous_region_suggested','total_region_suggestions')

def measure(report,ref,cat):
    if report['source_sha256']!=ref['source_sha256']:raise ValueError('Reference belongs to another photo')
    if (report['width'],report['height'])!=(ref['width'],ref['height']):raise ValueError('Geometry mismatch')
    rows=report['rows']; refs=ref['regions'];assigned={r['id']:[] for r in refs}; unmatched=[];ambiguous=[];overlap_labels=set()
    ds=decisions(report); totals=dict.fromkeys(COUNTS,0); details=[]
    for r in rows:
        l,t,b,u=r['box']; x=(l+b)/2;y=(t+u)/2
        targets=[a['id'] for a in refs if a['box'][0]<=x<=a['box'][2] and a['box'][1]<=y<=a['box'][3]]
        if len(targets)==1:assigned[targets[0]].append(r)
        elif targets:ambiguous.append(r);overlap_labels.update(targets)
        else:unmatched.append(r)
    totals['unmatched_regions']=len(unmatched)
    totals['unmatched_suggested']=sum(ds[r['id']]['suggestion'] is not None for r in unmatched)
    totals['ambiguous_region_suggested']=sum(ds[r['id']]['suggestion'] is not None for r in ambiguous)
    totals['total_region_suggestions']=sum(x['suggestion'] is not None for x in ds.values())
    for a in refs:
        expected=a['expected']; matches=assigned[a['id']]; item=cat.names.get(key(expected)) if expected is not None else None
        scope='unknown' if expected is None else 'out_of_catalog' if item is None else 'eligible' if item['eligible'] else 'excluded'
        totals[scope+'_labels']+=1
        single=len(matches)==1 and a['id'] not in overlap_labels; names=[c['name'] for c in matches[0]['candidates'][:3]] if single else []
        suggested=ds[matches[0]['id']]['suggestion'] if single else None
        if len(matches)>1 or a['id'] in overlap_labels:
            totals['ambiguous_labels']+=1
            totals['ambiguous_region_suggested']+=sum(ds[r['id']]['suggestion'] is not None for r in matches)
        hit1=bool(names and expected is not None and key(names[0])==key(expected)); hit3=bool(expected is not None and any(key(n)==key(expected) for n in names))
        correct=suggested is not None and expected is not None and key(suggested)==key(expected)
        if scope=='eligible':
            totals['eligible_top1']+=hit1;totals['eligible_top3']+=hit3
            totals['eligible_suggested']+=suggested is not None
            totals['eligible_correct_suggestion']+=correct
            totals['eligible_wrong_suggestion']+=suggested is not None and not correct
            totals['eligible_abstained']+=suggested is None
        else:totals[scope+'_suggested']+=suggested is not None
        details.append(dict(id=a['id'],expected=expected,scope=scope,regions=[r['id'] for r in matches],top3=names,suggestion=suggested,top1_hit=hit1 if scope=='eligible' else None,top3_hit=hit3 if scope=='eligible' else None))
    return dict(totals=totals,details=details,decisions=ds,unmatched_regions=[r['id'] for r in unmatched],overlapping_reference_regions=[r['id'] for r in ambiguous],**FLAGS)

def rates(totals):
    def div(a,b):return totals[a]/totals[b] if totals[b] else None
    return dict(top1=div('eligible_top1','eligible_labels'),top3=div('eligible_top3','eligible_labels'),coverage=div('eligible_suggested','eligible_labels'),selective_accuracy=div('eligible_correct_suggestion','eligible_suggested'))
