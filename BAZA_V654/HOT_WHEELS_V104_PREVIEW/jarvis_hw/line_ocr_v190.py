"""Run offline OCR on verified V182 crops in single-line mode, retaining raw TSV and engine identity."""
import os,subprocess,tempfile
from pathlib import Path
from .label_enhance_v182 import verify
from .tesseract_v116 import decode_tsv
from .workflow import digest,read_input
from .transfer import encoded,write_new
from .evidence import FLAGS


def execute(blob,report,folder,out,exe='tesseract'):
    bundle=verify(blob,report,folder);out=Path(out)
    if not bundle['files']:raise ValueError('No images selected')
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    env=dict(os.environ,OMP_THREAD_LIMIT='1')
    version=subprocess.run([exe,'--version'],capture_output=True,check=True,timeout=10,env=env).stdout.decode().splitlines()[0]
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp);paths=[]
        for f in bundle['files']:
            data=read_input(Path(folder)/f['file'])
            if digest(data)!=f['sha256']:raise ValueError('Changed crop after verification')
            p=t/f['file'];p.write_bytes(data);paths.append(p)
        q=t/'images.txt';q.write_text(''.join(str(p)+'\n' for p in paths))
        r=subprocess.run([exe,str(q),'stdout','-l','eng','--psm','7','tsv'],capture_output=True,timeout=90,env=env)
    (out/'raw.tsv').write_bytes(r.stdout);(out/'stderr.txt').write_bytes(r.stderr)
    r.check_returncode();rows=decode_tsv(r.stdout,bundle['files'])
    meta=dict(schema='jarvis-line-ocr-v190',engine=version,language='eng',psm=7,bundle_sha256=digest(encoded(bundle)),raw_sha256=digest(r.stdout),stderr_sha256=digest(r.stderr),images=len(rows),lines=sum(len(x['lines']) for x in rows),apple_vision=False,**FLAGS)
    write_new(out/'metadata.json',meta)
    return meta


def load_result(blob,report,folder,out):
    import json
    b=verify(blob,report,folder);out=Path(out)
    if out.is_symlink():raise ValueError('Symlink result')
    meta=json.loads(read_input(out/'metadata.json'));raw=read_input(out/'raw.tsv');err=read_input(out/'stderr.txt')
    if meta.get('schema')!='jarvis-line-ocr-v190' or meta.get('bundle_sha256')!=digest(encoded(b)) or meta.get('raw_sha256')!=digest(raw) or meta.get('stderr_sha256')!=digest(err) or meta.get('language')!='eng' or meta.get('psm')!=7 or meta.get('apple_vision') is not False or any(meta.get(k) is not False for k in FLAGS):raise ValueError('OCR evidence mismatch')
    rows=decode_tsv(raw,b['files'])
    if meta['images']!=len(rows) or meta['lines']!=sum(len(x['lines']) for x in rows):raise ValueError('Wrong OCR counts')
    return b,meta,rows
