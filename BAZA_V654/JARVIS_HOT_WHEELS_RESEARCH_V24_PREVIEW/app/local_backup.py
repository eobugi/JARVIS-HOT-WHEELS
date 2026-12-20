"""Explicit local backup of the SQLite database and managed photos, no cloud."""
from pathlib import Path
from hashlib import sha256
import sqlite3,zipfile,tempfile,json,argparse,re

def backup(root,out):
    root=Path(root).expanduser().resolve();out=Path(out).expanduser();db=root/'catalog.sqlite3'
    if not db.is_file(): raise ValueError('Brak bazy')
    with tempfile.TemporaryDirectory() as temp:
        snapshot=Path(temp)/'catalog.sqlite3'; src=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True); dst=sqlite3.connect(snapshot)
        try:
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError('Baza kopii nie przechodzi integrity_check')
        finally:dst.close();src.close()
        entries={'catalog.sqlite3':snapshot}; photos=root/'photos'; missing=[]
        conn=sqlite3.connect(snapshot)
        try:
            for raw, in conn.execute('SELECT payload FROM cars'):
                for name in json.loads(raw)['photos']:
                    p=Path(name)
                    if p.parent!=photos or not p.is_file() or p.is_symlink() or not re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',p.name):missing.append(name);continue
                    if sha256(p.read_bytes()).hexdigest()!=p.stem:missing.append(name);continue
                    entries['photos/'+p.name]=p
        finally:conn.close()
        # Do not silently claim portability of old absolute paths or external references.
        info={'format':'LOCAL_BUSINESS_BACKUP_1','original_root':str(root),'external_or_missing_photo_references':missing,'restore_note':'Baza zawiera ścieżki bezwzględne; przy zmianie katalogu wymagane ręczne zweryfikowane odtworzenie. Nie importuj do istniejącej bazy.'}
        with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
            manifest={}
            for name,p in entries.items():
                raw=p.read_bytes();z.writestr(name,raw);manifest[name]=sha256(raw).hexdigest()
            raw=json.dumps(info,ensure_ascii=False,indent=2).encode();z.writestr('INFO.json',raw);manifest['INFO.json']=sha256(raw).hexdigest()
            z.writestr('MANIFEST.sha256',''.join(f'{h}  {n}\n' for n,h in sorted(manifest.items())))
        with zipfile.ZipFile(out) as z:
            if z.testzip() is not None or any(sha256(z.read(n)).hexdigest()!=h for n,h in manifest.items()):raise ValueError('Błąd kopii')
        return info
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output');p.add_argument('--data-dir',default=str(Path.home()/'.jarvis-ebay'));a=p.parse_args();print(json.dumps(backup(a.data_dir,a.output),ensure_ascii=False,indent=2))
