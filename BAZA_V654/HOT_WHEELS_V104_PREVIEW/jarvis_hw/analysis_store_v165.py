"""Private immutable content-addressed repository for verified V160/V162 records."""
import json,os,stat,tempfile
from pathlib import Path
from .monitor_config_v140 import private_dir,unique
from .transfer import encoded,hash_ok
from .workflow import digest
from .valuation_snapshot_v160 import verify as verify_snapshot
from .valuation_bundle_v162 import verify as verify_bundle

MAX_BYTES=16*1024*1024
KINDS={'snapshot':verify_snapshot,'bundle':verify_bundle}

def check(kind,obj):
    if kind not in KINDS:raise ValueError('Unknown kind')
    KINDS[kind](obj)
    raw=encoded(obj)
    if len(raw)>MAX_BYTES:raise ValueError('Record too large')
    return raw,digest(raw)

def load(root,kind,key):
    if kind not in KINDS or not hash_ok(key):raise ValueError('Invalid record identifier')
    p=private_dir(root)/f'{kind}_{key}.json'
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_mode&0o077 or s.st_uid!=os.getuid() or s.st_size>MAX_BYTES:raise ValueError('Unsafe record')
        raw=f.read(MAX_BYTES+1)
    if digest(raw)!=key:raise ValueError('Record digest mismatch')
    obj=json.loads(raw,object_pairs_hook=unique)
    if check(kind,obj)[0]!=raw:raise ValueError('Noncanonical record')
    return obj

def put(root,kind,obj):
    root=private_dir(root);raw,key=check(kind,obj);p=root/f'{kind}_{key}.json'
    # Atomic publication without replacing existing objects. A crash may leave a temporary file.
    fd,tmp=tempfile.mkstemp(prefix='.pending_',dir=root)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        try:os.link(tmp,p)
        except FileExistsError:
            if encoded(load(root,kind,key))!=raw:raise ValueError('Existing record mismatch')
        dfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
    finally:os.unlink(tmp)
    return key

def register(root,bundle):
    check('bundle',bundle)
    snapshot=put(root,'snapshot',bundle['arguments']['snapshot'])
    key=put(root,'bundle',bundle)
    return {'snapshot':snapshot,'bundle':key,'live_actions':False}
