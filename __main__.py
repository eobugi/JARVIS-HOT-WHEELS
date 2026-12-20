"""One compact work package, local read only, no network or application execution."""
import ast, hashlib, json, os, re, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath
sha=lambda b:hashlib.sha256(b).hexdigest()
LIMIT=30_000_000
PATTERNS=[rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',rb'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}',rb'\bAKIA[A-Z0-9]{16}\b',rb'\bgh[pousr]_[A-Za-z0-9]{30,}',rb'\bxox[baprs]-[A-Za-z0-9-]{15,}',rb'(?i)authorization\s*[:=]\s*[\"\']?bearer\s+[A-Za-z0-9._~-]{30,}']
# The above literal patterns are adjusted below by builder if necessary.
def verify(z):
    if z.testzip() is not None: raise ValueError('CRC FAIL')
    names=z.namelist(); assert len(names)==len(set(names))
    expected={n:h for h,n in (l.split('  ',1) for l in z.read('MANIFEST.sha256').decode().splitlines())}
    assert set(expected)==set(names)-{'MANIFEST.sha256'}
    assert all(sha(z.read(n))==h for n,h in expected.items())

def main():
    source=Path(sys.argv[0]).resolve(); home=Path.home(); project=home/'Downloads/JARVIS HOT WHEELS'; day=project/'02 Kopie zapasowe/2026-12-14'; base=home/'Documents/JARVIS_HW7_V654_BACKUP.1uu7ri'
    target=source.with_name('HW_V705_ROBOCZA.zip')
    if target.exists(): raise FileExistsError('Paczka robocza juz istnieje. Nie nadpisano.')
    with zipfile.ZipFile(source) as z:
        verify(z); data={n:z.read(n) for n in z.namelist() if n!='MANIFEST.sha256'}
    needs=json.loads(data['BRAKI_DO_UZUPELNIENIA.json']); done=[]; absent=[]; blocked=[]; seen=set(); origins=json.loads(data['INDEKS_ZRODEL.json'])
    assert sum(x['bytes'] for x in needs)<3_000_000
    for r in needs:
        logical=PurePosixPath(r['path']); dest=r['dest']; dp=PurePosixPath(dest)
        assert not dp.is_absolute() and '..' not in dp.parts and dest not in data and dest not in seen; seen.add(dest)
        assert '..' not in logical.parts and not logical.is_absolute()
        if logical.parts[0]=='BAZA_V434_V654' and logical.parts[1]=='V654': root=base; rel=Path(*logical.parts[1:]); assert dest=='BAZA_V654/'+Path(*logical.parts[2:]).as_posix()
        elif logical.parts[0]=='PROJEKT' and 'HW_TEST_V424.ZGIx0Y' in logical.parts: root=project; rel=Path(*logical.parts[1:]); assert dest.startswith('DOWODY_M1_V424/')
        else: raise ValueError('Unexpected source path')
        f=root/rel; b=None
        if f.is_file() and not f.is_symlink() and f.resolve()==f.absolute() and f.stat().st_size==r['bytes']:
            candidate=f.read_bytes()
            if sha(candidate)==r['sha256']: b=candidate
        # Fallback to already existing local verified migration chunks, never new large packs.
        if b is None:
            chunks=(r.get('migration') or {}).get('chunks',[])
            if chunks:
                try:
                    seq=[]
                    for c in chunks:
                        part=Path(c['part']); assert part.name==str(part) and part.name.startswith('HW_M1_UZUPELNIENIE_') and part.suffix=='.zip'
                        q=day/'UZUPELNIENIE_M1'/part
                        if q.is_symlink() or q.stat().st_size>LIMIT: raise ValueError('invalid part')
                        with zipfile.ZipFile(q) as zz: x=zz.read(c['member'])
                        assert len(x)==c['bytes'] and sha(x)==c['sha256']; seq.append(x)
                    candidate=b''.join(seq)
                    if len(candidate)==r['bytes'] and sha(candidate)==r['sha256']: b=candidate
                except (OSError,ValueError,KeyError,AssertionError,zipfile.BadZipFile): pass
        if b is None: absent.append(r); continue
        if any(re.search(p,b) for p in PATTERNS): blocked.append({'path':r['path'],'reason':'potential secret pattern'});continue
        if dest.endswith('.py'):ast.parse(b,filename=dest)
        data[dest]=b; done.append(dest);origins.append({'path':dest,'bytes':len(b),'sha256':sha(b),'source':r['path']})
    data['INDEKS_ZRODEL.json']=json.dumps(origins,ensure_ascii=False,indent=2).encode()
    status={'selected_local_files':len(needs),'added':done,'missing':absent,'blocked':blocked,'status':'PAKIET ROBOCZY; ARCHIWIZACJA NIEZAKONCZONA','security_review':'Wzorce sekretow nie gwarantuja braku danych poufnych. Sprawdz przed wyslaniem.','application_tests':'NOT_RUN'}
    data['STAN_UZUPELNIENIA.json']=json.dumps(status,ensure_ascii=False,indent=2).encode()
    data['MANIFEST.sha256']=''.join(f'{sha(b)}  {n}\n' for n,b in sorted(data.items())).encode()
    with tempfile.TemporaryDirectory(dir=source.parent) as tmp:
        temp=Path(tmp)/target.name
        with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for n,b in sorted(data.items()):z.writestr(n,b)
        assert temp.stat().st_size<=LIMIT
        with zipfile.ZipFile(temp) as z:verify(z)
        # Atomic creation; never overwrite another archive.
        os.link(temp,target)
    print('PAKIET ROBOCZY:',target)
    print('DODANO:',len(done),'BRAKI:',len(absent),'ZATRZYMANO:',len(blocked))
    print('PASS CRC i SHA256, bajty:',target.stat().st_size,'SHA256:',sha(target.read_bytes()))
    print('ARCHIWIZACJA NIEZAKONCZONA. Nie zmieniono zrodel. Nie wysylaj prywatnych danych.')
    if absent or blocked: print('Szczegoly brakow w STAN_UZUPELNIENIA.json')
if __name__=='__main__':main()
