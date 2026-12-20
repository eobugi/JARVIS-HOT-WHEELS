"""EBAY20: verify and restore a trusted local business backup into a NEW directory only."""
import argparse,json,re,sqlite3,zipfile,os,shutil
from pathlib import Path
from hashlib import sha256
from .audit import inspect
from .intake import image_type

MAX_TOTAL=2*1024**3

def verify(archive,expected_sha):
    p=Path(archive)
    if not re.fullmatch(r'[a-f0-9]{64}',expected_sha):raise ValueError('Wymagany niezależnie zapisany SHA256 kopii')
    with p.open('rb') as f:
        h=sha256()
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
        if h.hexdigest()!=expected_sha:raise ValueError('SHA256 kopii niezgodne')
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            entries=z.infolist();names=[x.filename for x in entries]
            if len(names)!=len(set(names)) or len(names)>20000 or sum(x.file_size for x in entries)>MAX_TOTAL:raise ValueError('Limit lub powtórzone pliki')
            if not {'INFO.json','MANIFEST.sha256','catalog.sqlite3'}<=set(names):raise ValueError('Brak plików kopii')
            if any(n not in ('INFO.json','MANIFEST.sha256','catalog.sqlite3') and not re.fullmatch(r'photos/[a-f0-9]{64}\.(jpg|png|webp)',n) for n in names):raise ValueError('Niedozwolona ścieżka ZIP')
            if any(x.file_size>50*1024*1024 for x in entries if x.filename.startswith('photos/')):raise ValueError('Za duże zdjęcie')
            manifest={}
            for line in z.read('MANIFEST.sha256').decode().splitlines():
                digest,sep,name=line.partition('  ')
                if not sep or not re.fullmatch(r'[a-f0-9]{64}',digest) or name in manifest:raise ValueError('Nieprawidłowy manifest')
                manifest[name]=digest
            if set(manifest)!=set(names)-{'MANIFEST.sha256'}:raise ValueError('Niezgodny zestaw manifestu')
            for name,digest in manifest.items():
                with z.open(name) as stream:
                    h=sha256()
                    for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
                if h.hexdigest()!=digest:raise ValueError('Niezgodny plik: '+name)
                if name.startswith('photos/'):
                    pp=Path(name)
                    if pp.stem!=digest or image_type(z.read(name))!=pp.suffix:raise ValueError('Niezgodne zdjęcie')
            info=json.loads(z.read('INFO.json'))
            if info.get('format')!='LOCAL_BUSINESS_BACKUP_1' or info.get('external_or_missing_photo_references')!=[] or not isinstance(info.get('original_root'),str) or not Path(info['original_root']).is_absolute():raise ValueError('Kopia niekompletna lub nieobsługiwana')
            return info,manifest

def restore(archive,destination,expected_sha,confirmation):
    if confirmation!='RESTORE_TO_NEW_DIRECTORY':raise ValueError('Wymagane potwierdzenie odtworzenia do nowego katalogu')
    info,manifest=verify(archive,expected_sha)
    dest=Path(destination).expanduser().absolute()
    if dest.exists() or dest.is_symlink():raise ValueError('Katalog docelowy już istnieje')
    dest.mkdir(mode=0o700,parents=False)
    try:
        dest=dest.resolve();(dest/'photos').mkdir(mode=0o700)
        with zipfile.ZipFile(archive) as z:
            for n,digest in manifest.items():
                if n=='INFO.json':continue
                with z.open(n) as src,(dest/n).open('xb') as out:
                    h=sha256()
                    for chunk in iter(lambda:src.read(1024*1024),b''):h.update(chunk);out.write(chunk)
                    if h.hexdigest()!=digest:raise ValueError('Kopia zmieniła się')
        old=Path(info['original_root'])/'photos'
        def path(p):
            x=Path(p);n='photos/'+x.name
            if x.parent!=old or n not in manifest:raise ValueError('Brak przenośnego odwołania zdjęcia')
            return str(dest/n)
        def photo_records(records):
            for r in records:
                r['path']=path(r['path'])
                if Path(r['path']).stem!=r['sha256']:raise ValueError('Niezgodny dowód zdjęcia')
        db=sqlite3.connect(dest/'catalog.sqlite3')
        try:
            db.execute('PRAGMA trusted_schema=OFF');db.execute('PRAGMA foreign_keys=ON')
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            allowed={'cars','purchases','units','drafts','comps','sales','listing_observations','adjustments','stock_events','stock_returns','identification','opportunities','storage_locations','dispatch','dispatch_packages','dispatch_package_lines','dispatch_corrections'}
            if 'cars' not in tables or not tables<=allowed or db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view')").fetchone():raise ValueError('Nieznany schemat kopii')
            with db:
                for sku,raw in db.execute('SELECT sku,payload FROM cars').fetchall():
                    c=json.loads(raw);c['photos']=[path(p) for p in c['photos']];db.execute('UPDATE cars SET payload=? WHERE sku=?',(json.dumps(c,ensure_ascii=False),sku))
                if 'drafts' in tables:
                    for sku,raw in db.execute('SELECT sku,payload FROM drafts').fetchall():
                        d=json.loads(raw);photo_records(d['photos']);db.execute('UPDATE drafts SET payload=? WHERE sku=?',(json.dumps(d,ensure_ascii=False),sku))
                if 'identification' in tables:
                    for sku,raw in db.execute('SELECT sku,evidence FROM identification').fetchall():
                        d=json.loads(raw);photo_records(d['packet']['photos']);db.execute('UPDATE identification SET evidence=? WHERE sku=?',(json.dumps(d,ensure_ascii=False),sku))
                report=inspect(db,dest/'photos')
                if not report['ok']:raise ValueError('Kontrola odtworzenia nieudana: '+str(report['errors']))
        finally:db.close()
        return {'restored_to':str(dest),'activated':False,'audit':report,'original_untouched':True}
    except BaseException:
        shutil.rmtree(dest);raise

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('destination');p.add_argument('--sha256',required=True);p.add_argument('--confirm-new-directory',action='store_true');a=p.parse_args();print(json.dumps(restore(a.archive,a.destination,a.sha256,'RESTORE_TO_NEW_DIRECTORY' if a.confirm_new_directory else ''),ensure_ascii=False,indent=2))
