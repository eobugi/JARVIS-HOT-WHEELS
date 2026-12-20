"""EBAY80: verify and restore cumulative project backup into a NEW directory.
Not a business database restore. No activation or deletion of original archives.
"""
import argparse,hashlib,json,re,stat,zipfile,os,shutil,tempfile
from pathlib import Path,PurePosixPath

def digest_file(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def safe_names(z):
    names=set()
    for i in z.infolist():
        n=i.filename;p=PurePosixPath(n)
        if not n or p.is_absolute() or p.as_posix()!=n or '..' in p.parts or '\\' in n or ':' in n or i.is_dir() or stat.S_ISLNK(i.external_attr>>16) or n in names:raise ValueError('Niebezpieczna lub powtórzona ścieżka ZIP')
        names.add(n)
    return names

def manifest(blob):
    out={}
    for line in blob.decode('utf-8').splitlines():
        h,sep,n=line.partition('  ')
        if not sep or not re.fullmatch('[a-f0-9]{64}',h) or not n or n in out:raise ValueError('Błędny manifest')
        out[n]=h
    if not out:raise ValueError('Pusty manifest')
    return out

def check(z,name):
    names=safe_names(z); entries=manifest(z.read(name))
    if set(entries)!=names-{name}:raise ValueError('Niekompletny manifest')
    for n,h in entries.items():
        d=hashlib.sha256()
        with z.open(n) as f:
            for b in iter(lambda:f.read(1024*1024),b''):d.update(b)
        if d.hexdigest()!=h:raise ValueError('SHA256: '+n)
    return entries

def restore(base,delta,dest):
    base,delta,dest=map(Path,(base,delta,dest))
    if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():raise ValueError('Wymagany nowy katalog z istniejącym rodzicem')
    with zipfile.ZipFile(base) as b,zipfile.ZipFile(delta) as d:
        bm=check(b,'MANIFEST.sha256');dm=check(d,'DELTA_MANIFEST.sha256');meta=json.loads(d.read('DELTA.json'))
        if meta.get('base')!=base.name or meta.get('base_sha256')!=digest_file(base) or meta.get('cumulative') is not True or meta.get('base_manifest_entries')!=len(bm):raise ValueError('Niezgodna baza przyrostu')
        overlay={n[8:]:h for n,h in dm.items() if n.startswith('payload/')}
        merged={**bm,**overlay};expected=manifest(d.read('MERGED_MANIFEST.sha256'))
        if 'MANIFEST.sha256' in overlay or merged!=expected or len(merged)!=meta.get('merged_manifest_entries'):raise ValueError('Niezgodny manifest odtworzenia')
        # Reserve the exact output path exclusively; failure only removes this new directory.
        dest.mkdir(mode=0o700)
        try:
            for n,h in merged.items():
                target=dest/n;target.parent.mkdir(parents=True,exist_ok=True)
                with (d.open('payload/'+n) if n in overlay else b.open(n)) as src,target.open('xb') as out:shutil.copyfileobj(src,out)
                if digest_file(target)!=h:raise ValueError('Błąd odtworzenia: '+n)
            (dest/'MANIFEST.sha256').write_bytes(d.read('MERGED_MANIFEST.sha256'))
        except BaseException:
            shutil.rmtree(dest);raise
    return {'verified_files':len(merged),'destination':str(dest),'activated':False,'originals_deleted':False,'checkpoint':meta.get('checkpoint')}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('base');p.add_argument('delta');p.add_argument('destination');a=p.parse_args();print(json.dumps(restore(a.base,a.delta,a.destination),ensure_ascii=False,indent=2))
