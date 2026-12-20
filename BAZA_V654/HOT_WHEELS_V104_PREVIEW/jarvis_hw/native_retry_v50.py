"""Local Apple Vision on retry crops and mapping into original photo coordinates."""
import argparse,json,platform,subprocess
from pathlib import Path
from .workflow import read_input,read_saved,digest
from .transfer import encoded,write_new
from .evidence import FLAGS,box_valid,validate_observations
from .crop_retry_v49 import plan

def verify(scan,folder):
    folder=Path(folder); p=json.loads(read_input(folder/'plan.json')); base=plan(scan)
    if any(p.get(k)!=v for k,v in base.items()):raise ValueError('Plan mismatch')
    if p.get('photo_verified_locally') is not True or p.get('photo_sha256')!=scan['source_sha256']:raise ValueError('Original photo required')
    files=p['files'];expected={(r['id']+'_'+v+'.png',r['id'],v) for r in p['regions'] for v in ('rgb','contrast')}
    if len(files)!=len(expected) or {(f['file'],f['region'],f['variant']) for f in files}!=expected:raise ValueError('Unexpected crop files')
    for f in files:
        if digest(read_input(folder/f['file']))!=f['sha256']:raise ValueError('Crop hash mismatch')
    return p

def merge(scan,p,results):
    validate_observations(scan)
    if p.get('scan_sha256')!=digest(encoded(scan)) or p.get('source_sha256')!=scan['source_sha256']:raise ValueError('Wrong scan')
    files={f['file']:f for f in p['files']};regions={r['id']:r for r in p['regions']};seen=set();added=[];errors=[];w,h=scan['width'],scan['height']
    if not isinstance(results,list) or len(results)!=len(files):raise ValueError('Incomplete OCR response')
    for item in results:
        name=item['file']
        if name not in files or name in seen:raise ValueError('Unexpected or duplicate result')
        seen.add(name);f=files[name];l,t,r,b=regions[f['region']]['rect']; lines=item['lines']
        if item.get('error'):
            if lines:raise ValueError('Conflicting OCR error and lines')
            errors.append(dict(file=name,error=str(item['error'])[:500]));continue
        if not isinstance(lines,list) or len(lines)>200:raise ValueError('Invalid crop lines')
        for o in lines:
            if not box_valid(o.get('box')):raise ValueError('Invalid crop coordinates')
            x,y,X,Y=o['box'];mapped=[(l+x*(r-l))/w,(t+y*(b-t))/h,(l+X*(r-l))/w,(t+Y*(b-t))/h]
            added.append(dict(text=o['text'],confidence=o['confidence'],box=mapped,tile='retry:'+name))
    if any(str(o['tile']).startswith('retry:') for o in scan['observations']):raise ValueError('Retry already applied')
    merged=dict(scan,observations=scan['observations']+added);validate_observations(merged)
    return merged,dict(added=len(added),errors=errors,source_sha256=scan['source_sha256'],native_ocr_verified_locally=False,**FLAGS)

def run_native(scan,folder,swift,out):
    if platform.system()!='Darwin':raise RuntimeError('Apple Vision requires macOS')
    p=verify(scan,folder);swift=Path(swift).resolve(); expected=(Path(__file__).resolve().parents[2]/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift').resolve()
    if swift!=expected or not swift.is_file():raise ValueError('Use bundled Vision source')
    results=[]
    for i in range(0,len(p['files']),20):
        paths=[str((Path(folder)/f['file']).resolve()) for f in p['files'][i:i+20]]
        result=subprocess.run(['/usr/bin/swift',str(swift),*paths],capture_output=True,check=True,timeout=240)
        results.extend(json.loads(result.stdout))
    merged,stats=merge(scan,p,results)
    write_new(out,dict(schema='jarvis-native-retry-v50',plan_sha256=digest(encoded(p)),original_scan_sha256=digest(encoded(scan)),merged_scan_sha256=digest(encoded(merged)),results=results,stats=stats,native_execution_claim=True,swift_sha256=digest(read_input(swift))))
    return stats

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--saved-scan',required=True);p.add_argument('--crops',required=True);p.add_argument('--swift',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(run_native(read_saved(a.saved_scan)[0],a.crops,a.swift,a.out)))
if __name__=='__main__':main()
