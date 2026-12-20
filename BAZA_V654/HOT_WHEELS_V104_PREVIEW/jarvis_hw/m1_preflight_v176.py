"""Local first-acceptance readiness: verify a limited set of files, never credentials/network."""
import hashlib, platform, re, sys, stat
from pathlib import Path

FILES = ('JARVIS_PRIORYTET_M1_ALARMY.md','ODBIOR_M1_ALARMY_V129.md','ODBIOR_M1_ALARMY_V139.md', *('HOT_WHEELS_V104_PREVIEW/jarvis_hw/'+n+'.py' for n in ('alarm_acceptance_v129','pushover_v127','ebay_browse_v128','listing_acceptance_v139','auction_state_v122','delivery_queue_v125','delivery_worker_v126')), 'HOT_WHEELS_V104_PREVIEW/checkpoints/V124_SYNTHETIC/watch.sqlite3')

def acceptance_plan():
    return {'priorytet':'Najpierw rzeczywisty alarm iPhone na M1; potem eBay DE.', 'kroki':[
        {'id':'isolate','opis':'Izolacja kopii i pełna kontrola manifestu.'},
        {'id':'demo','opis':'Symulacja V129 bez sieci.'},
        {'id':'push-normal','opis':'Osobna zgoda, test zwykłego alarmu i potwierdzenie na iPhonie.'},
        {'id':'push-urgent','opis':'Osobna zgoda, pilny alarm i test zablokowanego ekranu.'},
        {'id':'ebay-probe','opis':'Autoryzowany odczyt eBay DE, jeśli dostęp produkcyjny jest przyznany.'},
        {'id':'listing-v139','opis':'Dopiero po powyższych odbiorach: jedna ręcznie sprawdzona aukcja, osobna zgoda.'}],
        'instrukcja':'ODBIOR_M1_ALARMY_V129.md; ODBIOR_M1_ALARMY_V139.md', 'sekrety':'Tylko lokalnie przez TTY, nigdy w czacie ani schowku.', 'siec':False,'wysylka':False}

def regular(root,name):
    p=root
    if p.is_symlink():raise ValueError('Symlink root')
    for part in name.split('/'):
        p=p/part
        if p.is_symlink():raise ValueError('Symlink')
    if not stat.S_ISREG(p.stat().st_mode):raise ValueError('Not regular')
    return p

def preflight(root):
    root=Path(root)
    files=[]; entries={}; manifest_ok=False
    try:
        p=regular(root,'MANIFEST.sha256')
        if p.stat().st_size>8*1024*1024:raise ValueError('Manifest too large')
        for line in p.read_text(encoding='utf8').splitlines():
            h,n=line.split('  ',1)
            if not re.fullmatch('[a-f0-9]{64}',h) or not n or n in entries or n.startswith('/') or any(x in ('','.','..') for x in n.split('/')):raise ValueError('Manifest format')
            entries[n]=h
        manifest_ok=True
    except (OSError,ValueError,UnicodeError):pass
    for name in FILES:
        state='niezweryfikowany'
        try:
            p=regular(root,name)
            if p.stat().st_size>32*1024*1024:raise ValueError('File too large')
            if manifest_ok and name in entries:state='zgodny' if hashlib.sha256(p.read_bytes()).hexdigest()==entries[name] else 'niezgodny'
        except (OSError,ValueError):state='brak_lub_niebezpieczny'
        files.append({'plik':name,'stan':state})
    return {'manifest_poprawny_format':manifest_ok,'pliki':files,'pliki_zgodne':all(f['stan']=='zgodny' for f in files),'zakres':'Tylko pliki pierwszego odbioru, nie pełna kontrola kopii.', 'system':platform.system(),'architektura':platform.machine(),'python':platform.python_version(),'tty':sys.stdin.isatty(),'alarm_fizyczny':'niezweryfikowany_tym_testem','ebay':'niezweryfikowany_tym_testem','siec':False,'wysylka':False}
