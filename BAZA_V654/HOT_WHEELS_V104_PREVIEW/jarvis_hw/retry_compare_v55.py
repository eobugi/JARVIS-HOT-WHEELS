"""V55: compare audited OCR retries, including regressions and quarantined lines."""
import argparse,json,tempfile,shutil
from pathlib import Path
from . import native_retry_v50 as retry, vision_merge_v54 as audited, replay_v46,holdout_v48,label_reference,transfer
from .workflow import read_input,read_saved,digest,review_html
from .evidence import FLAGS

def execute(saved,crops,receipt,catalog,out,reference=None,known=(),reference_photo=None):
    scan,blob,*_=read_saved(saved);p=retry.verify(scan,crops);r=json.loads(read_input(receipt))
    merged,stats=audited.verify_receipt(scan,p,r)
    cat,*before=replay_v46.run(scan,catalog);_,*after=replay_v46.run(merged,catalog)
    result=dict(schema='jarvis-retry-comparison-v55',source_sha256=scan['source_sha256'],catalog_sha256=digest(read_input(catalog)),receipt_sha256=digest(read_input(receipt)),native_execution_claim=r.get('native_execution_claim') is True,native_ocr_verified_locally=False,independence_verified=False,stats=stats,before_regions=len(before[-1]['rows']),after_regions=len(after[-1]['rows']),**FLAGS)
    result['quality']={'partial':bool(stats['quarantined'] or stats['errors']), 'automatic_promotion':False, 'native_confirmed':False}
    if reference_photo and not reference:raise ValueError('Reference photo requires reference')
    if reference:
        ref=json.loads(read_input(reference))
        if ref.get('schema')==holdout_v48.SCHEMA:
            if reference_photo:raise ValueError('Holdout requires exact original photo')
            holdout_v48.validate(ref,blob,known);fixed=dict(source_sha256=ref['source_sha256'],rows=[x for x in ref['regions'] if x['expected'] is not None]);kind=ref['kind']
        else:
            # Explicitly permit the separately hashed V42 development screenshot only.
            ref_blob=read_input(reference_photo) if reference_photo else blob
            label_reference.validate(ref,scan,ref_blob);fixed=ref;kind='development'
            result['reference_photo_matches_original']=digest(ref_blob)==scan['source_sha256']
        result.update(reference_kind=kind,reference_sha256=digest(read_input(reference)),before=dict(label_reference.compare(before[-1],fixed,cat),kind=kind),after=dict(label_reference.compare(after[-1],fixed,cat),kind=kind))
    if reference:
        previous={x['id']:x for x in result['before']['details']}
        changes=[]
        for row in result['after']['details']:
            old=previous[row['id']]
            if old['top1']!=row['top1'] or old['top3']!=row['top3']:
                changes.append(dict(id=row['id'],expected=row['expected'],scope=row['scope'],before=old['top1'],after=row['top1'],top1_change=int(row['top1_hit'])-int(old['top1_hit']),top3_change=int(row['top3_hit'])-int(old['top3_hit'])))
        result['changes']=changes
        result['quality'].update(top1_improved=sum(x['top1_change']>0 for x in changes),top1_regressed=sum(x['top1_change']<0 for x in changes),top3_improved=sum(x['top3_change']>0 for x in changes),top3_regressed=sum(x['top3_change']<0 for x in changes))
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix='.v55-',dir=out.parent))
    try:
        for name,obj in [('comparison',result),('before',before[-1]),('after',after[-1]),('merged_scan',merged)]: (tmp/(name+'.json')).write_bytes(transfer.encoded(obj)+b'\n')
        (tmp/'review.html').write_text(review_html(after[-1],blob).replace('JARVIS V31','JARVIS V55 (review only)'),encoding='utf-8')
        (tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(f.read_bytes())}  {f.name}\n' for f in sorted(tmp.iterdir())))
        if out.exists():raise FileExistsError(out)
        tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--saved-scan',required=True);p.add_argument('--crops',required=True);p.add_argument('--receipt',required=True);p.add_argument('--catalog',required=True);p.add_argument('--out',required=True);p.add_argument('--reference');p.add_argument('--reference-photo');p.add_argument('--known-development',required=True);a=p.parse_args();known=json.loads(read_input(a.known_development));
    if not isinstance(known,list) or not all(transfer.hash_ok(h) for h in known):raise ValueError('Bad known hash list')
    r=execute(a.saved_scan,a.crops,a.receipt,a.catalog,a.out,a.reference,set(known),a.reference_photo);print(json.dumps({k:v for k,v in r.items() if k not in ('before','after')},ensure_ascii=False))
if __name__=='__main__':main()
