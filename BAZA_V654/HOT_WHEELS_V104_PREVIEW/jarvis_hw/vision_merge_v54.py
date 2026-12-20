"""Audited retry merge. Invalid native observations are quarantined, never guessed."""
from .vision_geometry_v52 import normalize
from .evidence import validate_observations,box_valid,FLAGS
from .workflow import digest
from .transfer import encoded
from .vision_capture_v53 import BATCH

def merge(scan,p,results):
    validate_observations(scan)
    if p.get('scan_sha256')!=digest(encoded(scan)) or p.get('source_sha256')!=scan['source_sha256']:raise ValueError('Wrong scan')
    files={f['file']:f for f in p['files']};regions={r['id']:r for r in p['regions']};seen=set();added=[];errors=[];audit=[];total=0;clipped=0;w,h=scan['width'],scan['height']
    if not isinstance(results,list) or len(results)!=len(files):raise ValueError('Incomplete OCR response')
    if any(str(o['tile']).startswith('retry:') for o in scan['observations']):raise ValueError('Retry already applied')
    for item in results:
        name=item['file']
        if name not in files or name in seen:raise ValueError('Unexpected or duplicate result')
        seen.add(name);f=files[name];l,t,r,b=regions[f['region']]['rect'];lines=item['lines']
        if not isinstance(lines,list) or len(lines)>200:raise ValueError('Invalid crop lines')
        if item.get('error'):
            if lines:raise ValueError('Conflicting OCR error and lines')
            errors.append(dict(file=name,error=str(item['error'])[:500]));continue
        for i,o in enumerate(lines):
            total+=1;raw=o.get('box') if isinstance(o,dict) else None;fixed,reason=normalize(raw)
            entry=dict(file=name,index=i,raw_box=raw,reason=reason)
            if fixed is not None:
                x,y,X,Y=fixed;mapped=[(l+x*(r-l))/w,(t+y*(b-t))/h,(l+X*(r-l))/w,(t+Y*(b-t))/h]
                text=o.get('text');conf=o.get('confidence')
                if not isinstance(text,str) or not 1<=len(text)<=1000 or type(conf) not in (int,float) or not 0<=conf<=1 or not box_valid(mapped):fixed=None;entry['reason']='invalid_observation'
                else:
                    added.append(dict(text=text,confidence=conf,box=mapped,tile='retry:'+name))
                    if reason=='clipped':clipped+=1;entry.update(fixed_box=fixed,mapped_box=mapped);audit.append(entry)
            if fixed is None:audit.append(entry)
    merged=dict(scan,observations=scan['observations']+added);validate_observations(merged)
    return merged,dict(added=len(added),total_lines=total,clipped=clipped,quarantined=total-len(added),errors=errors,audit=audit,source_sha256=scan['source_sha256'],native_ocr_verified_locally=False,**FLAGS)

def make_receipt(scan,p,results,journal):
    merged,stats=merge(scan,p,results)
    return dict(schema='jarvis-native-retry-v54',plan_sha256=digest(encoded(p)),original_scan_sha256=digest(encoded(scan)),merged_scan_sha256=digest(encoded(merged)),results=results,stats=stats,journal=journal,native_execution_claim=journal['identity']['native_execution_claim'] is True)

def verify_receipt(scan,p,r):
    if r.get('schema')!='jarvis-native-retry-v54':raise ValueError('Wrong receipt schema')
    j=r['journal'];ident=j['identity'];native=ident.get('native_execution_claim');batches=j['batches'];names=[f['file'] for f in p['files']]
    if ident.get('schema')!='jarvis-vision-journal-v53' or ident.get('scan_sha256')!=digest(encoded(scan)) or ident.get('plan_sha256')!=digest(encoded(p)) or type(native) is not bool or ident.get('batch_size')!=BATCH:raise ValueError('Wrong journal identity')
    if len(batches)!=(len(names)+BATCH-1)//BATCH:raise ValueError('Incomplete journal')
    from .transfer import hash_ok
    if not hash_ok(ident.get('swift_sha256')):raise ValueError('Wrong Swift hash')
    for i,rec in enumerate(batches):
        if rec.get('file')!=f'batch_{i*BATCH:04d}.json' or rec.get('count')!=len(names[i*BATCH:(i+1)*BATCH]) or not hash_ok(rec.get('sha256')) or rec.get('semantic_sha256')!=digest(encoded(r['results'][i*BATCH:(i+1)*BATCH])):raise ValueError('Bad journal record')
    if r!=make_receipt(scan,p,r['results'],j):raise ValueError('Retry receipt mismatch')
    return merge(scan,p,r['results'])
