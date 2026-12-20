"""M1 acceptance on the development images, not a held-out test. Read only."""
from pathlib import Path
import sys,json,zipfile,hashlib,io
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from verify_release import verify
from app import group_photo,vision_local
from name_match import suggest,compact
from PIL import Image,ImageOps

def strip(blob):
    with Image.open(io.BytesIO(blob)) as im:
        w,h=im.size
        im=ImageOps.autocontrast(im.crop((0,int(h*.55),w,h)).convert('L'))
        im=im.resize((im.width*3,im.height*3),Image.Resampling.LANCZOS)
        out=io.BytesIO();im.save(out,'PNG');return out.getvalue()

def combine(a,b):
    if a['status']=='ambiguous' or b['status']=='ambiguous':return '', 'ambiguous'
    if a['name'] and b['name'] and a['name']!=b['name']:return '', 'conflict'
    return (a['name'] or b['name']), 'review' if a['name'] or b['name'] else 'no_match'

def main():
    print('SHA256 OK:',verify(ROOT),flush=True)
    names=json.loads((ROOT/'preview_v15/development_names.json').read_text())
    if sys.platform!='darwin':raise SystemExit('Native Apple Vision requires macOS')
    stats={k:0 for k in ('scored','full_correct','full_wrong','full_abstain','strip_correct','strip_wrong','strip_abstain','combined_correct','combined_wrong','combined_abstain')}
    with zipfile.ZipFile(ROOT/'preview_v15/HOT_WHEELS_TEST_78.zip') as z:
        for case in json.loads(z.read('reference.json')):
            blob=z.read(case['file'])
            if hashlib.sha256(blob).hexdigest()!=case['sha256']:raise ValueError('Photo hash mismatch')
            _,parts=group_photo.split(blob,case['layout'])
            if len(parts)!=len(case['rows']):raise ValueError('Crop count mismatch')
            uploads=[(r['id']+'.png',data) for r,(_,data) in zip(case['rows'],parts)]
            full=vision_local.native(uploads); bottom=vision_local.native([(n,strip(b)) for n,b in uploads])
            full={x['observation']['file']:x['text'] for x in full};bottom={x['observation']['file']:x['text'] for x in bottom}
            for r in case['rows']:
                n=r['id']+'.png';a=suggest(full[n],names);b=suggest(bottom[n],names);c,status=combine(a,b); exp=r['expected']
                if exp is not None:
                    stats['scored']+=1
                    for key,v in [('full',a['name']),('strip',b['name']),('combined',c)]:
                        stats[key+('_abstain' if not v else '_correct' if compact(v)==compact(exp) else '_wrong')]+=1
                print(json.dumps(dict(id=r['id'],expected=exp,full=a['name'],strip=b['name'],combined=c,status=status,ocr_full=full[n],ocr_strip=bottom[n],confirmed=False),ensure_ascii=False),flush=True)
    print(json.dumps(dict(**stats,development=True,independent=False,native_ocr=True,automatic_layout=False,business_db_used=False,network_used=False)),flush=True)
if __name__=='__main__':main()
