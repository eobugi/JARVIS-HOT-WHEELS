"""Durable, resumable raw Vision batch journal; no automatic transfer."""
import json,platform,subprocess,os,tempfile
from pathlib import Path
from .native_retry_v50 import verify
from .workflow import digest,read_input
from .transfer import encoded,write_new
BATCH=20

def parse(raw,names):
    def invalid(s):raise ValueError('Nonfinite JSON: '+s)
    rows=json.loads(raw,parse_constant=invalid)
    if not isinstance(rows,list) or len(rows)!=len(names) or any(not isinstance(x,dict) or not isinstance(x.get('file'),str) for x in rows) or sorted(x['file'] for x in rows)!=sorted(names):raise ValueError('Wrong batch files')
    return rows

def atomic_new(path,blob):
    # Publish only complete bytes, never replace an existing journal entry.
    fd,tmp=tempfile.mkstemp(prefix='.pending-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(blob);f.flush();os.fsync(f.fileno())
        os.link(tmp,path)
    finally:os.unlink(tmp)

def identity(scan,p,swift):
    return dict(schema='jarvis-vision-journal-v53',scan_sha256=digest(encoded(scan)),plan_sha256=digest(encoded(p)),swift_sha256=digest(read_input(swift)),batch_size=BATCH)

def collect(scan,folder,swift,journal,runner=None,*,native=False):
    p=verify(scan,folder);folder=Path(folder).resolve();swift=Path(swift).resolve();journal=Path(journal)
    if native:
        if runner is not None or platform.system()!='Darwin':raise RuntimeError('Native capture requires macOS and bundled runner')
        expected=(Path(__file__).resolve().parents[2]/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift').resolve()
        if swift!=expected:raise ValueError('Use bundled Vision source')
        def runner(paths):return subprocess.run(['/usr/bin/swift',str(swift),*paths],capture_output=True,check=True,timeout=240).stdout
    elif runner is None:raise ValueError('Fixture runner required')
    meta=identity(scan,p,swift)|{'native_execution_claim':native}
    journal.mkdir(parents=True,exist_ok=True)
    if journal.is_symlink():raise ValueError('Symlink journal')
    m=journal/'session.json'
    if m.exists():
        if json.loads(read_input(m))!=meta:raise ValueError('Journal belongs to different inputs')
    else:atomic_new(m,encoded(meta))
    result=[];records=[]
    for i in range(0,len(p['files']),BATCH):
        names=[f['file'] for f in p['files'][i:i+BATCH]];path=journal/f'batch_{i:04d}.json';check=journal/f'batch_{i:04d}.sha256'
        if path.exists():
            raw=read_input(path)
            if not check.exists() or read_input(check).decode()!=digest(raw):raise ValueError('Missing or mismatched batch checksum; raw retained')
        else:
            if check.exists():raise ValueError('Orphan batch checksum')
            raw=runner([str(folder/n) for n in names]);atomic_new(path,raw);atomic_new(check,digest(raw).encode())
        # Save raw bytes even if a response cannot be parsed; no silent re-run.
        rows=parse(raw,names);result.extend(rows);records.append(dict(file=path.name,sha256=digest(raw),count=len(rows),semantic_sha256=digest(encoded(rows))))
    return p,result,dict(identity=meta,batches=records)
