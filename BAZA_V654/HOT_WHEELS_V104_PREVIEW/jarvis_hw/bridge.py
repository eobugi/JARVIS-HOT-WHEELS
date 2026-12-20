"""V36: explicit human name review bridge to the existing V17/V24 CSV format.
Creates a new review folder. Never changes the original or the business database.
"""
import argparse,csv,io,json,re,sys
from pathlib import Path
from .workflow import read_saved,read_input,digest
from .evidence import FLAGS,box_valid
from .spatial import overlap
from .transfer import write_new

HEADER=['id','decision','name','note']
def read_verified_report(folder,scan,hashes):
    folder=Path(folder)
    if folder.is_symlink():raise ValueError('Symlink folder')
    manifest=read_input(folder/'MANIFEST.sha256').decode();entries={}
    for line in manifest.splitlines():
        h,n=line.split('  ',1)
        if not re.fullmatch('[a-f0-9]{64}',h) or not re.fullmatch('[A-Za-z0-9_.-]+',n) or n in ('.','..','MANIFEST.sha256') or n in entries:raise ValueError('Invalid report manifest')
        entries[n]=h
    if not {'report.json','scan.json'}<=set(entries):raise ValueError('Missing report files')
    for n,h in entries.items():
        if digest(read_input(folder/n))!=h:raise ValueError('Report manifest mismatch')
    blob=read_input(folder/'report.json');r=json.loads(blob)
    if r.get('schema')!='jarvis-candidate-audit-v1' or r.get('source_sha256')!=scan['source_sha256'] or r.get('input_hashes',{}).get('saved_evidence')!=hashes or entries['scan.json']!=hashes['scan.json'] or any(r.get(k) is not False for k in FLAGS):raise ValueError('Report does not belong to original scan')
    ids=set()
    for row in r['rows']:
        if not isinstance(row.get('id'),str) or row['id'] in ids or not box_valid(row.get('box')):raise ValueError('Invalid report region')
        ids.add(row['id'])
    return r,digest(blob)

def mapping(scan,r):
    ids=set();rows=[]
    for label in scan['labels']:
        ident=label['id']
        if not isinstance(ident,str) or not re.fullmatch(scan['source_sha256'][:16]+r'-L\d{4}',ident) or ident in ids or not box_valid(label.get('box')) or label.get('confirmed') is not False:raise ValueError('Invalid legacy label')
        ids.add(ident)
        matches=[row for row in r['rows'] if overlap(label['box'],row['box'])>=.65]
        rows.append({'legacy_id':ident,'legacy_name':label['name'],'matching_regions':[x['id'] for x in matches],'suggestions':[a['name'] for a in matches[0]['candidates'][:3]] if len(matches)==1 else [],'status':'review_required' if len(matches)==1 else 'ambiguous_or_missing'})
    # Multiple old labels pointing to a single new region are not safe one-to-one mappings.
    counts={}
    for row in rows:
        for rid in row['matching_regions']:counts[rid]=counts.get(rid,0)+1
    for row in rows:
        if any(counts[rid]>1 for rid in row['matching_regions']):row['status']='ambiguous_or_missing';row['suggestions']=[]
    return rows

def prepare(saved,review):
    scan,_,_,hashes,_=read_saved(saved);r,h=read_verified_report(review,scan,hashes)
    return {'schema':'jarvis-legacy-review-plan-v36','source_sha256':scan['source_sha256'],'scan_sha256':hashes['scan.json'],'report_sha256':h,'review_sha256':digest(read_input(Path(saved)/'review.csv')),'manual_sha256':digest(read_input(Path(saved)/'manual.csv')),'rows':mapping(scan,r),**FLAGS}

def csv_text(rows):
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=HEADER,delimiter=';',lineterminator='\n');w.writeheader();w.writerows(rows);return f.getvalue()

def export_review(saved,review,decisions_path,out,legacy_root,*,consent=False):
    if consent is not True:raise ValueError('Explicit human review required')
    saved,review,out=map(Path,(saved,review,out))
    if out.exists() or out.is_symlink():raise FileExistsError(out)
    scan,blob,_,hashes,original=read_saved(saved);r,h=read_verified_report(review,scan,hashes);plan=mapping(scan,r)
    payload=json.loads(read_input(decisions_path))
    if set(payload)!={'source_sha256','scan_sha256','report_sha256','review_sha256','manual_sha256','decisions'} or (payload['source_sha256'],payload['scan_sha256'],payload['report_sha256'])!=(scan['source_sha256'],hashes['scan.json'],h):raise ValueError('Decisions belong to another review')
    # Use the real, unchanged V17 parser and validation rules (used by V18–V24).
    sys.path.insert(0,str(Path(legacy_root).resolve()))
    from preview_v17.review import validate,decisions,manual_rows
    validate(scan,blob)
    oldbytes=read_input(saved/'review.csv');old=oldbytes.decode('utf-8-sig');manual=read_input(saved/'manual.csv')
    if (payload['review_sha256'],payload['manual_sha256'])!=(digest(oldbytes),digest(manual)):raise ValueError('Original review changed after planning')
    current=decisions(scan,old);manual_rows(scan,manual.decode('utf-8-sig'))
    by={x['id']:{k:x[k] for k in HEADER} for x in current};seen=set()
    if not isinstance(payload['decisions'],list) or len(payload['decisions'])>len(by):raise ValueError('Invalid decision list')
    for x in payload['decisions']:
        if not isinstance(x,dict) or set(x)!=set(HEADER) or x['id'] not in by or x['id'] in seen:raise ValueError('Invalid human decision')
        seen.add(x['id']);ident=x['id'];oldrow=by[ident]
        if oldrow['decision']!='pending':raise ValueError('Existing reviewed name is protected')
        if x['decision'] not in ('accept','correct','reject'):raise ValueError('Use explicit decision')
        # User may supply a manual correction, even if no algorithm suggestion exists.
        # "accept" must match the old suggestion; changed name uses "correct".
        if any(not isinstance(x[k],str) for k in HEADER) or not x['note'].strip():raise ValueError('Explicit note required')
        by[ident]=x
    new=csv_text(list(by.values()));decisions(scan,new)
    # mkdir is exclusive: never overwrite originals or an existing folder.
    out.mkdir(mode=0o700)
    try:
        for name,data in original.items():(out/name).write_bytes(data)
        (out/'evidence_hashes.json').write_bytes(read_input(saved/'evidence_hashes.json'))
        (out/'review.csv').write_text(new,encoding='utf-8');(out/'manual.csv').write_bytes(manual)
        (out/'bridge_audit.json').write_text(json.dumps({'plan':plan,'human_decisions':payload,'original_review_sha256':digest(oldbytes),'new_review_sha256':digest(new.encode('utf-8')),**FLAGS},ensure_ascii=False,indent=2),encoding='utf-8')
    except BaseException:
        import shutil;shutil.rmtree(out);raise
    return {'updated_name_reviews':len(seen),'output':str(out),**FLAGS}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('prepare','export'):
        a=s.add_parser(cmd);a.add_argument('saved');a.add_argument('review');a.add_argument('--out',required=True)
        if cmd=='export':a.add_argument('--decisions',required=True);a.add_argument('--legacy-root',required=True);a.add_argument('--human-reviewed',action='store_true')
    a=p.parse_args()
    if a.cmd=='prepare':write_new(a.out,prepare(a.saved,a.review))
    else:print(json.dumps(export_review(a.saved,a.review,a.decisions,a.out,a.legacy_root,consent=a.human_reviewed)))
if __name__=='__main__':main()
