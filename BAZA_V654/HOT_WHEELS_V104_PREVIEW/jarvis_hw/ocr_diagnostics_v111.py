"""Reconcile every saved OCR observation with report; quantify loss, not car count."""
from collections import Counter
from .evidence import FLAGS, validate_observations, box_valid
from .workflow import digest
from .transfer import encoded


def audit(scan,report):
    observations=validate_observations(scan)
    if any(report.get(k)!=scan[k] for k in ('source_sha256','width','height')) or any(report.get(k) is not False for k in FLAGS):raise ValueError('Report mismatch')
    source={f'O{i+1:05d}':o for i,o in enumerate(observations)}; used=set();counts=Counter(); regions=[];orphans=[]
    def match(o):
        k=o['id']
        if k not in source or k in used or any(o.get(f)!=source[k][f] for f in ('text','tile','box','confidence')):raise ValueError('Invalid or repeated observation '+k)
        used.add(k)
    ids=set()
    for row in report['rows']:
        if row['id'] in ids or not box_valid(row['box']):raise ValueError('Invalid region')
        ids.add(row['id'])
        for o in row['observations']:match(o)
        status=row['status'];counts[status]+=1
        regions.append(dict(id=row['id'],status=status,box=row['box'],read_count=len(row['observations']),max_confidence=max((o['confidence'] for o in row['observations']),default=None),has_candidate=bool(row['candidates'])))
    for o in report['unassigned']:
        match(o);orphans.append(dict(o))
    if used!=set(source):raise ValueError('Report lost observations')
    return dict(schema='jarvis-ocr-diagnostics-v111',source_sha256=scan['source_sha256'],report_sha256=digest(encoded(report)),observations=len(source),assigned=len(source)-len(orphans),unassigned=len(orphans),reasons=dict(Counter(o['reason'] for o in orphans)),statuses=dict(counts),regions=regions,orphans=orphans,physical_count=None,**FLAGS)
