"""Parse complete historical unittest logs without reclassifying failures as passes."""
import hashlib,re
from collections import Counter

HEADER=re.compile(r'^(ERROR|FAIL): (.+)$',re.M)
RESULT=re.compile(r'^(.+) \.\.\. (ok|ERROR|FAIL)$',re.M)

def triage(raw):
    text=raw.decode('utf-8'); outcomes={}
    for name,state in RESULT.findall(text):
        if name in outcomes:raise ValueError('Duplicate result')
        outcomes[name]=state
    summary=re.search(r'^Ran (\d+) tests? in [\d.]+s\s*\n\s*FAILED \(failures=(\d+), errors=(\d+)\)\s*\Z',text,re.M)
    if not summary:raise ValueError('Incomplete or unsupported log')
    total,fail,err=map(int,summary.groups());counts=Counter(outcomes.values())
    if len(outcomes)!=total or counts['FAIL']!=fail or counts['ERROR']!=err:raise ValueError('Result totals disagree')
    blocks=list(HEADER.finditer(text));details=[];seen=set()
    for i,m in enumerate(blocks):
        state,name=m.groups();expected='FAIL' if state=='FAIL' else 'ERROR'
        if name in seen or outcomes.get(name)!=expected:raise ValueError('Traceback mismatch')
        seen.add(name);body=text[m.end():blocks[i+1].start() if i+1<len(blocks) else summary.start()]
        missing=re.findall(r"^FileNotFoundError: \[Errno 2\] No such file or directory: '[^'\n]*/examples/(real_photos/photo_\d{2}\.webp|group_acceptance/collection_\d+\.webp)'$",body,re.M)
        details.append(dict(test=name,state=state,category='missing_historical_image' if len(missing)==1 else 'unresolved',dependency='examples/'+missing[0] if len(missing)==1 else None))
    if len(seen)!=fail+err:raise ValueError('Missing traceback')
    return dict(log_sha256=hashlib.sha256(raw).hexdigest(),total=total,passed=counts['ok'],failures=fail,errors=err,missing_image_errors=sum(d['category']=='missing_historical_image' for d in details),unresolved=sum(d['category']=='unresolved' for d in details),details=details,all_passed=False)
