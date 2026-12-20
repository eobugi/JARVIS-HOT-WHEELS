"""EBAY84: standalone archive verification and content-coverage evidence; read only."""
from pathlib import Path
import zipfile
from .project_restore import check,digest_file

def coverage(old,new):
    old,new=map(Path,(old,new))
    with zipfile.ZipFile(old) as a,zipfile.ZipFile(new) as b:
        am=check(a,'MANIFEST.sha256');bm=check(b,'MANIFEST.sha256')
    hashes=set(bm.values()); absent=[n for n,h in am.items() if h not in hashes]
    return {'old':old.name,'new':new.name,'old_entries':len(am),'new_entries':len(bm),'missing_content':absent,'all_bytes_covered':not absent,'deletion_permitted':False,'new_sha256':digest_file(new)}

def unpack(archive,dest):
    dest=Path(dest)
    if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():raise ValueError('Nowy katalog wymagany')
    import shutil
    with zipfile.ZipFile(archive) as z:
        entries=check(z,'MANIFEST.sha256');dest.mkdir(mode=0o700)
        try:
            for n,h in entries.items():
                f=dest/n;f.parent.mkdir(parents=True,exist_ok=True)
                with z.open(n) as src,f.open('xb') as dst:shutil.copyfileobj(src,dst)
                if digest_file(f)!=h:raise ValueError('Niezgodny hash: '+n)
            (dest/'MANIFEST.sha256').write_bytes(z.read('MANIFEST.sha256'))
        except BaseException:
            shutil.rmtree(dest);raise
    return {'verified_files':len(entries),'activated':False,'originals_deleted':False}
if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['coverage','unpack']);p.add_argument('a');p.add_argument('b');a=p.parse_args();print(json.dumps((coverage if a.mode=='coverage' else unpack)(a.a,a.b),ensure_ascii=False,indent=2))
