"""EBAY75: read-only rotation plan for named standalone JARVIS archives; no deletion."""
from pathlib import Path,PurePosixPath
from hashlib import sha256
import zipfile,re,json,stat
FULL=re.compile(r'JARVIS_HOT_WHEELS_EBAY(\d+)_ARCHIVE01_PARTIAL\.zip')
DELTA=re.compile(r'JARVIS_HOT_WHEELS_EBAY\d+_PRZYROST(?:_ROTACJA)?_PARTIAL\.zip')
def verify(path):
    with zipfile.ZipFile(path) as z:
        names=z.namelist();files=set(names)
        if len(files)!=len(names) or 'MANIFEST.sha256' not in files:raise ValueError('Niejednoznaczny ZIP')
        for info in z.infolist():
            p=PurePosixPath(info.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in info.filename or info.is_dir() or stat.S_ISLNK(info.external_attr>>16):raise ValueError('Niebezpieczna ścieżka ZIP')
        seen=set()
        for line in z.read('MANIFEST.sha256').decode().splitlines():
            h,n=line.split(maxsplit=1);n=n.lstrip('*').removeprefix('./')
            if n in seen or n=='MANIFEST.sha256' or not re.fullmatch(r'[0-9a-f]{64}',h) or n not in files:raise ValueError('Nieprawidłowy manifest')
            with z.open(n) as f:
                digest=sha256()
                for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
            if digest.hexdigest()!=h:raise ValueError('Niezgodny hash: '+n)
            seen.add(n)
        if seen!=files-{'MANIFEST.sha256'}:raise ValueError('Niepełny manifest')
        return len(seen)
def plan(directory,keep=5):
    if type(keep) is not int or keep<1:raise ValueError('Limit kopii')
    root=Path(directory);full=[];protected=set();errors=[]
    for p in root.iterdir():
        if not p.is_file() or p.is_symlink():continue
        m=FULL.fullmatch(p.name)
        if m:full.append((int(m.group(1)),p))
        if DELTA.fullmatch(p.name):
            try:
                with zipfile.ZipFile(p) as z:
                    d=json.loads(z.read('DELTA.json'));base=d['base']
                if not FULL.fullmatch(base):raise ValueError('Nieznana baza')
                protected.add(base)
                if not (root/base).is_file():errors.append('Brak bazy: '+base)
            except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile) as e:errors.append(p.name+': '+str(e))
    full.sort(reverse=True); newest=full[:keep];verified=[]
    for _,p in newest:
        try:verified.append({'name':p.name,'entries':verify(p)})
        except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as e:errors.append(p.name+': '+str(e))
    # No proof of prior content preservation is implied by manifest verification.
    candidates=[p.name for _,p in full[keep:] if p.name not in protected] if not errors else []
    return {'standalone_count':len(full),'retain':[p.name for _,p in newest],'verified':verified,'protected_bases':sorted(protected),'review_candidates':candidates,'errors':errors,'deletion_permitted':False,'deleted':[],'note':'Przed usunięciem wymagane odtworzenie i dowód zachowania całej wcześniejszej historii; załączniki rozmów poza zakresem.'}
if __name__=='__main__':
    import sys
    print(json.dumps(plan(sys.argv[1]),ensure_ascii=False,indent=2))
