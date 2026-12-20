"""Explicit local backup from the panel, no arbitrary destination and no cloud."""
from datetime import datetime,timezone
from pathlib import Path
from hashlib import sha256
from uuid import uuid4
from .local_backup import backup
from .local_restore import verify

def create(root, confirmed):
    if confirmed is not True:raise ValueError('Potwierdź utworzenie lokalnej kopii')
    root=Path(root).resolve(); folder=root/'backups'
    if folder.is_symlink():raise ValueError('Katalog kopii nie może być dowiązaniem')
    folder.mkdir(mode=0o700,exist_ok=True)
    name='jarvis-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:12]+'.zip'
    path=folder/name
    info=backup(root,path)
    h=sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    digest=h.hexdigest()
    if info['external_or_missing_photo_references']:
        return {'file':str(path),'sha256':digest,'archive_verified':False,'warning':'Kopia niekompletna, brak zdjęć. Nie używaj do odtwarzania.'}
    verify(path,digest)
    return {'file':str(path),'sha256':digest,'archive_verified':True,'warning':'Zapisz SHA256 niezależnie. Kopia lokalna bez szyfrowania; nie wysyłaj prywatnych danych.'}

def list_local(root):
    import re
    folder=Path(root).resolve()/'backups'
    if folder.is_symlink():raise ValueError('Katalog kopii nie może być dowiązaniem')
    if not folder.exists():return []
    return sorted((p.name for p in folder.iterdir() if p.is_file() and not p.is_symlink() and re.fullmatch(r'jarvis-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}\.zip',p.name)),reverse=True)

def restore_local(root,name,expected_sha,confirmed):
    from .local_restore import restore
    if confirmed is not True:raise ValueError('Potwierdź odtworzenie do osobnego katalogu')
    root=Path(root).resolve()
    if name not in list_local(root):raise ValueError('Wybierz istniejącą lokalną kopię')
    folder=root/'restored'
    if folder.is_symlink():raise ValueError('Katalog odtworzeń nie może być dowiązaniem')
    folder.mkdir(mode=0o700,exist_ok=True)
    return restore(root/'backups'/name,folder/('restore-'+uuid4().hex),expected_sha,'RESTORE_TO_NEW_DIRECTORY')
