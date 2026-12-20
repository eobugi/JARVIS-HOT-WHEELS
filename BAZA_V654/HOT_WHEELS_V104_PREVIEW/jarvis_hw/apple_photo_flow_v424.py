"""V420-424: private offline photo -> OCR -> proposals -> review, no valuation."""
import argparse
import json
import os
from pathlib import Path
from . import apple_auto_v414 as auto, apple_auto_review_v419 as review
from .evidence import FLAGS, box_valid
from .monitor_config_v140 import private_dir, private_file
from .transfer import write_new, hash_ok
from .workflow import read_input, digest

sha=auto.sha
PREP='jarvis-photo-prep-v424'
RESULT='jarvis-photo-result-v424'
SUPPLEMENT='jarvis-photo-supplement-v424'
MODES=('native_runner','imported_unverified')


def external(root,path):
    root=Path(root).resolve();path=Path(path).absolute()
    if path.resolve().is_relative_to(root):raise ValueError('Output must be outside application root')
    return path


def new_dir(root,path):
    path=external(root,path);private_dir(path.parent);path.mkdir(mode=0o700);return path


def write_blob(path,data):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(data)


def local_bytes(path):return read_input(private_file(path))


def parse_json(blob):
    from .monitor_config_v140 import unique
    return json.loads(blob,object_pairs_hook=unique)

def local_json(path):return parse_json(local_bytes(path))
def external_json(path):return parse_json(read_input(path))


def exact(folder,names):
    folder=private_dir(folder)
    if {p.name for p in folder.iterdir()}!=set(names):raise ValueError('Incomplete or unexpected workflow files')
    return folder


def anchored(folder,name,schema,expected):
    r=local_json(folder/name)
    if not hash_ok(expected) or sha(r)!=expected or r.get('schema')!=schema or any(r.get(k) is not False for k in FLAGS):raise ValueError('Receipt anchor mismatch')
    return r


# V420: freeze once and make an immutable-in-intent private copy of the input.
def prepare(root,photo,out):
    blob=read_input(photo);p=auto.freeze(root);ph=sha(p)
    auto.verify_protocol(root,p,ph);auto.photo_image(blob,p)
    out=new_dir(root,out)
    write_blob(out/'source.image',blob);write_new(out/'protocol.json',p)
    m=auto.prepare(root,p,ph,out/'source.image',out/'input');mh=sha(m)
    r=dict(schema=PREP,protocol_sha256=ph,input_sha256=mh,photo_sha256=digest(blob),**FLAGS)
    write_new(out/'prepared.json',r);return r


def verify_prepared(root,folder,expected):
    folder=exact(external(root,folder),('source.image','protocol.json','input','prepared.json'))
    r=anchored(folder,'prepared.json',PREP,expected);p=local_json(folder/'protocol.json');private_dir(folder/'input');m=local_json(folder/'input'/'input.json')
    if set(r)!= {'schema','protocol_sha256','input_sha256','photo_sha256',*FLAGS} or digest(local_bytes(folder/'source.image'))!=r['photo_sha256'] or m['source_sha256']!=r['photo_sha256']:raise ValueError('Prepared source mismatch')
    auto.verify_input(root,p,r['protocol_sha256'],folder/'input',m,r['input_sha256'])
    for path in (folder/'input').iterdir():private_file(path)
    return folder,r,p,m


# V421: native or explicitly imported OCR, never silently fall back.
def finish(root,prepared,expected,out,*,raw_path=None):
    folder,r,p,m=verify_prepared(root,prepared,expected)
    target=external(root,out)
    if target.resolve().is_relative_to(folder.resolve()):raise ValueError('Result must be outside prepared bundle')
    if target.exists() or target.is_symlink():raise FileExistsError(target)
    private_dir(target.parent)
    args=(root,p,r['protocol_sha256'],folder/'input',m,r['input_sha256'])
    mode='native_runner' if raw_path is None else 'imported_unverified'
    raw=auto.native_read(*args) if raw_path is None else external_json(raw_path)
    pred=auto.predict(*args,raw);ph=sha(pred)
    desk=review.build(*args,raw,pred,ph,folder/'source.image')
    target=new_dir(root,target)
    write_new(target/'raw.json',raw);write_new(target/'prediction.json',pred)
    receipt=review.export(desk,target/'review')
    # V422: finish marker, raw/prediction/review hash binding. No native attestation.
    result=dict(schema=RESULT,prepared_sha256=expected,raw_sha256=sha(raw),prediction_sha256=ph,desk_sha256=receipt['desk_sha256'],mode=mode,native_origin_attested=False,physical_detection=False,**FLAGS)
    write_new(target/'result.json',result);return result


def run(root,photo,out):
    """One native-only command. Failure leaves a clearly incomplete private session."""
    out=new_dir(root,out);p=prepare(root,photo,out/'prepared');ph=sha(p)
    result=finish(root,out/'prepared',ph,out/'result')
    return dict(prepared_sha256=ph,result_sha256=sha(result),desk_sha256=result['desk_sha256'],panel=str(out/'result'/'review'/'review.html'),mode=result['mode'],**FLAGS)


def verify(root,prepared,expected,result,result_hash):
    folder,r,p,m=verify_prepared(root,prepared,expected)
    result=exact(external(root,result),('raw.json','prediction.json','review','result.json'))
    rr=anchored(result,'result.json',RESULT,result_hash)
    if set(rr)!={'schema','prepared_sha256','raw_sha256','prediction_sha256','desk_sha256','mode','native_origin_attested','physical_detection',*FLAGS} or rr['prepared_sha256']!=expected or rr['mode'] not in MODES or rr['native_origin_attested'] is not False or rr['physical_detection'] is not False:raise ValueError('Result binding or flags mismatch')
    raw=local_json(result/'raw.json');pred=local_json(result/'prediction.json')
    if sha(raw)!=rr['raw_sha256'] or sha(pred)!=rr['prediction_sha256']:raise ValueError('OCR or prediction hash mismatch')
    for path in private_dir(result/'review').iterdir():private_file(path)
    d=review.verify(result/'review',rr['desk_sha256'])
    replay=review.build(root,p,r['protocol_sha256'],folder/'input',m,r['input_sha256'],raw,pred,rr['prediction_sha256'],folder/'source.image')
    if replay!=d:raise ValueError('Review replay mismatch')
    return rr,d


# V423: separately record human-found missed labels and explicit whole-photo review.
# Neither an empty list nor an attestation proves all cars have been found.
def template(d,desk_hash):
    review.check(d,desk_hash)
    return dict(schema=SUPPLEMENT,desk_sha256=desk_hash,whole_photo_reviewed=False,note='',missed=[])


def audit(d,desk_hash,decision,supplement):
    reviewed=review.apply(d,desk_hash,decision)
    if not isinstance(supplement,dict) or set(supplement)!={'schema','desk_sha256','whole_photo_reviewed','note','missed'} or supplement['schema']!=SUPPLEMENT or supplement['desk_sha256']!=desk_hash or type(supplement['whole_photo_reviewed']) is not bool:raise ValueError('Supplement binding')
    note=supplement['note'];missed=supplement['missed']
    if not isinstance(note,str) or len(note)>500 or not isinstance(missed,list) or len(missed)>150:raise ValueError('Supplement limits')
    if supplement['whole_photo_reviewed'] and (not note.strip() or any(r['status']=='pending' for r in reviewed['rows'])):raise ValueError('Whole photo review requires note and no pending regions')
    rows=[]
    for item in missed:
        if not isinstance(item,dict) or set(item)!={'box','name','note'} or not box_valid(item['box']) or not all(isinstance(item[k],str) and 0<len(item[k].strip())<=500 for k in ('name','note')):raise ValueError('Invalid manually found label')
        if any(auto.iou(item['box'],r['box'])>=.7 for r in rows):raise ValueError('Duplicate manually found label')
        if any(r['status']=='label' and auto.iou(item['box'],r['box'])>=.7 for r in reviewed['rows']):raise ValueError('Already reviewed label; correct the existing region')
        rows.append(dict(id=f'M{len(rows)+1:04d}',box=item['box'],manual_name=item['name'].strip(),manual_note=item['note'].strip(),source='manual_missed_text',overlapping_regions=[r['id'] for r in reviewed['rows'] if auto.iou(item['box'],r['box'])>=.3]))
    return dict(schema='jarvis-photo-audit-v424',desk_sha256=desk_hash,reviewed=reviewed,supplement_sha256=sha(supplement),manually_found=rows,whole_photo_review_attested=supplement['whole_photo_reviewed'],whole_photo_note=note.strip(),pending=sum(r['status']=='pending' for r in reviewed['rows']),unreadable=sum(r['status']=='unreadable' for r in reviewed['rows']),physical_detection=False,independence_verified=False,**FLAGS)


def save_external(root,path,obj,protected=()):
    path=external(root,path)
    if any(path.resolve().is_relative_to(Path(p).resolve()) for p in protected):raise ValueError('Output must not modify workflow bundles')
    private_dir(path.parent);write_new(path,obj)


# V424: local CLI, explicit hashes, no browser automation or external services.
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('run','prepare','finish','verify','template','audit'):
        a=s.add_parser(cmd);a.add_argument('root')
        if cmd in ('run','prepare'):a.add_argument('photo')
        else:a.add_argument('prepared');a.add_argument('prepared_hash')
        if cmd in ('verify','template','audit'):a.add_argument('result');a.add_argument('result_hash')
        if cmd=='finish':a.add_argument('--import-raw')
        if cmd=='audit':a.add_argument('decisions');a.add_argument('supplement')
        if cmd!='verify':a.add_argument('--out',required=True)
    a=p.parse_args(argv)
    if a.cmd=='run':r=run(a.root,a.photo,a.out)
    elif a.cmd=='prepare':r={'prepared_sha256':sha(prepare(a.root,a.photo,a.out))}
    elif a.cmd=='finish':
        q=finish(a.root,a.prepared,a.prepared_hash,a.out,raw_path=a.import_raw);r=dict(result_sha256=sha(q),desk_sha256=q['desk_sha256'],mode=q['mode'],panel=str(Path(a.out).absolute()/'review'/'review.html'))
    else:
        q,d=verify(a.root,a.prepared,a.prepared_hash,a.result,a.result_hash);h=q['desk_sha256'];r=dict(verified=True,mode=q['mode'],desk_sha256=h,**FLAGS)
        if a.cmd in ('template','audit'):
            data=template(d,h) if a.cmd=='template' else audit(d,h,external_json(a.decisions),external_json(a.supplement))
            save_external(a.root,a.out,data,(a.prepared,a.result));r['output_sha256']=sha(data)
    print(json.dumps(r,ensure_ascii=False,sort_keys=True))

if __name__=='__main__':main()
