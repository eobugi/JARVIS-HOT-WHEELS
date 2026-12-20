"""Audit the legacy release and search available bytes, never by similar names."""
import hashlib,re,stat,zipfile,os
from pathlib import Path,PurePosixPath

def digest(raw):return hashlib.sha256(raw).hexdigest()
def manifest(raw):
    out={}
    for line in raw.decode('utf8').splitlines():
        h,n=line.split('  ',1)
        if not re.fullmatch('[a-f0-9]{64}',h) or '\\' in n or n in out or any(p in ('','.','..') for p in n.split('/')) or ':' in n:raise ValueError('Invalid manifest')
        out[n]=h
    if not out:raise ValueError('Empty manifest')
    return out

def regular(root,name):
    p=Path(root)
    if p.is_symlink():raise ValueError('Symlink root')
    for part in name.split('/'):
        p=p/part
        if p.is_symlink():raise ValueError('Symlink')
    if not stat.S_ISREG(p.stat().st_mode):raise ValueError('Not regular')
    return p

def audit(root):
    root=Path(root);raw=regular(root,'RELEASE.sha256').read_bytes();rows=[]
    for name,h in manifest(raw).items():
        try:p=regular(root,name);state='matching' if digest(p.read_bytes())==h else 'different'
        except FileNotFoundError:state='missing'
        except (OSError,ValueError):state='unsafe'
        rows.append(dict(path=name,sha256=h,state=state))
    return dict(release_sha256=digest(raw),rows=rows,complete=all(r['state']=='matching' for r in rows))

def locate(report,root,*,archives=()):
    """Search declared files plus one level of explicit ZIPs (bounded member size)."""
    root=Path(root);wanted={r['sha256'] for r in report['rows'] if r['state']=='missing'};matches={h:[] for h in wanted};skipped=[]
    for n,h in manifest(regular(root,'MANIFEST.sha256').read_bytes()).items():
        if h in wanted:
            try:
                if digest(regular(root,n).read_bytes())==h:matches[h].append(dict(file=n,member=None))
            except (OSError,ValueError):skipped.append(n)
    for n in archives:
        # Only relative, safe names accepted; no extracted archive members.
        manifest(('0'*64+'  '+n).encode());p=regular(root,n)
        with zipfile.ZipFile(p) as z:
            if len(z.infolist())>10000 or sum(i.file_size for i in z.infolist())>512*1024*1024:raise ValueError('Archive budget')
            for i in z.infolist():
                if i.is_dir():continue
                if i.file_size>64*1024*1024:skipped.append(n+':'+i.filename);continue
                h=digest(z.read(i))
                if h in wanted:matches[h].append(dict(file=n,member=i.filename))
    return dict(release_sha256=report['release_sha256'],matches=matches,archives=list(archives),skipped=skipped,recursive_archives=False)


def locate_inbox(report,inbox):
    """Explicit isolated directory of recovered files, no manifest or name assumption."""
    inbox=Path(inbox)
    if inbox.is_symlink() or not inbox.is_dir():raise ValueError('Invalid inbox')
    wanted={r['sha256'] for r in report['rows'] if r['state']=='missing'};matches={h:[] for h in wanted};skipped=[];count=0;total=0
    for folder,dirs,files in os.walk(inbox,followlinks=False):
        dirs[:]=sorted(d for d in dirs if not (Path(folder)/d).is_symlink())
        for name in sorted(files):
            count+=1
            if count>5000:raise ValueError('Inbox file budget')
            path=Path(folder)/name;n=path.relative_to(inbox).as_posix()
            try:
                manifest(('0'*64+'  '+n).encode());p=regular(inbox,n)
                size=p.stat().st_size
                if size>64*1024*1024:skipped.append(n);continue
                total+=size
                if total>512*1024*1024:raise OverflowError('Inbox byte budget')
                h=digest(p.read_bytes())
                if h in wanted:matches[h].append(dict(file=n,member=None))
            except (OSError,ValueError):skipped.append(n)
    return dict(release_sha256=report['release_sha256'],matches=matches,archives=[],skipped=skipped,recursive_archives=False,files_examined=count)
