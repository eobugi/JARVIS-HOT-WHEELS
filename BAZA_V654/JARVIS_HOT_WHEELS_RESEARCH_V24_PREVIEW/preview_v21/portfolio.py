"""Explicitly registered local workspaces; never discover or accept paths via HTTP."""
from pathlib import Path
from hashlib import sha256
from preview_v20.workspace import Workspace,compare
from preview_v18 import workflow as w

class Portfolio:
    def __init__(self,paths):
        if not 1<=len(paths)<=30:raise ValueError('Wskaż od 1 do 30 projektów')
        self.projects={}
        for path in paths:
            p=Path(path).absolute()
            if p.is_symlink() or not p.is_dir():raise ValueError('Nieprawidłowy katalog projektu')
            p=p.resolve(); key=sha256(str(p).encode()).hexdigest()
            if key in self.projects:raise ValueError('Powtórzony projekt')
            ws=Workspace(p);ws.load();ws.scenario_dir();self.projects[key]=ws
    def get(self,key):
        if key not in self.projects:raise ValueError('Nieznany projekt')
        return self.projects[key]
    def summary(self):
        out=[]
        for key,ws in self.projects.items():
            s=ws.load();lot=s['lot'];rows=lot['rows'];sc=ws.scenarios()
            out.append(dict(id=key,name=ws.path.name,revision=s['revision'],declared=lot['declared_quantity'],areas=len(rows),pending=sum(r['status']=='pending' for r in rows),distinct=sum(r['status']=='distinct' for r in rows),duplicates=sum(r['status']=='duplicate' for r in rows),reports=len(s['reports']),queue=len(w.queue(lot)),scenarios=[dict(id=r['id'],name=r['name'],stale=r['stale'],priced=r['result']['coverage']['priced'],declared=r['result']['coverage']['declared_quantity']) for r in sc],physical_count_verified=False,live_prices_verified=False))
        return out
    def compare(self,selected):
        if not 1<=len(selected)<=30:raise ValueError('Wybierz od 1 do 30 scenariuszy')
        pairs=[]
        for item in selected:
            key,sep,id=item.partition(':')
            if not sep:raise ValueError('Nieprawidłowy wybór')
            pairs.append((self.get(key),id))
        return compare(pairs)
