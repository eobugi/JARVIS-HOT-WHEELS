"""Private evidence ZIP: stopped monitor database and captures, never a resume bundle."""
import io,os,tempfile,zipfile,json,re
from pathlib import Path
from .monitor_config_v140 import private_dir,unique,validate
from .monitor_db_snapshot_v247 import snapshot,logical_check,read_private,fingerprint,DB,DB_LIMIT,CAP_RE,LIMIT
from .workflow import digest
from .transfer import encoded,hash_ok
SCHEMA='jarvis-monitor-forensic-v248'
MAX_ZIP=5*1024*1024
META='evidence.json'

def verify_bytes(cfg,raw,expected):
    if not hash_ok(expected) or type(raw) is not bytes or len(raw)>MAX_ZIP or digest(raw)!=expected:raise ValueError('Archive anchor')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        if len(infos)>22 or len(set(names))!=len(names) or not {DB,META}<=set(names):raise ValueError('Archive inventory')
        files={}
        for i in infos:
            n=i.filename
            if n not in (DB,META) and not CAP_RE.fullmatch(n):raise ValueError('Unexpected archive entry')
            limit=DB_LIMIT if n==DB else (8192 if n==META else LIMIT)
            if i.file_size>limit or i.compress_type!=zipfile.ZIP_STORED or i.flag_bits&1:raise ValueError('Archive bounds')
            files[n]=z.read(i)
    mraw=files.pop(META);meta=json.loads(mraw,object_pairs_hook=unique)
    summary=logical_check(cfg,files)
    canonical=dict(schema=SCHEMA,config_sha256=validate(cfg),snapshot_sha256=meta.get('snapshot_sha256'),files={n:digest(b) for n,b in files.items()},fingerprint=fingerprint(files),summary=summary,resume_allowed=False,source_authenticated=False)
    if not hash_ok(canonical['snapshot_sha256']) or mraw!=encoded(canonical)+b'\n':raise ValueError('Evidence metadata mismatch')
    return dict(archive_sha256=expected,**summary,resume_allowed=False,source_authenticated=False,network=False,push=False)

def verify(cfg,path,expected):
    p=Path(path);private_dir(p.parent);return verify_bytes(cfg,read_private(p,MAX_ZIP),expected)

def seal(cfg,directory,destination,expected,*,quiescent=False,confirmed=False):
    if confirmed is not True:raise ValueError('Explicit private evidence consent required')
    src=private_dir(directory).resolve();dest=private_dir(destination).resolve();release=Path(__file__).resolve().parents[2]
    if any(a==b or a.is_relative_to(b) or b.is_relative_to(a) for a,b in ((src,dest),(release,dest))):raise ValueError('Separate destination required')
    files,summary=snapshot(cfg,src,expected,quiescent=quiescent)
    meta=dict(schema=SCHEMA,config_sha256=validate(cfg),snapshot_sha256=expected,files={n:digest(b) for n,b in files.items()},fingerprint=fingerprint(files),summary=summary,resume_allowed=False,source_authenticated=False)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_STORED) as z:
        for n,b in sorted({**files,META:encoded(meta)+b'\n'}.items()):
            info=zipfile.ZipInfo(n);info.external_attr=0o100600<<16;z.writestr(info,b)
    raw=out.getvalue();h=digest(raw);result=verify_bytes(cfg,raw,h);target=dest/('forensic-'+h+'.zip')
    fd,tmp=tempfile.mkstemp(prefix='.forensic-',dir=dest)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.link(tmp,target,follow_symlinks=False)
        # Unlink only our temporary staging file; never an earlier copy.
    finally:os.unlink(tmp)
    fd=os.open(dest,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    return dict(result,state='sealed')
