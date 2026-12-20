"""Local, versioned workspace. No changes to original V17 evidence or stock."""
import copy, json, os, re, shutil, tempfile, fcntl
from pathlib import Path
from contextlib import contextmanager
from datetime import date
from preview_v18 import workflow as w
from app.profit import Costs

COST_FIELDS=tuple(Costs.__dataclass_fields__)
DEFAULT_COSTS={k:'' for k in COST_FIELDS}
FILES={'scan.json','review.html','review.csv','manual.csv','evidence_hashes.json','source.jpg','source.png','source.webp'}

def encode(x):return (json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n').encode()
def create(path,folders,quantity):
    p=Path(path).absolute()
    if p.exists() or p.is_symlink():raise ValueError('Katalog projektu już istnieje')
    folders=[Path(f) for f in folders];lot=w.intake(folders,quantity)
    with tempfile.TemporaryDirectory(dir=p.parent,prefix='.jarvis19-') as tmp:
        stage=Path(tmp)/'project';stage.mkdir(mode=0o700);(stage/'sources').mkdir();(stage/'revisions').mkdir()
        for f,s in zip(folders,lot['source_evidence']):
            target=stage/'sources'/s['photo'];target.mkdir()
            for x in f.iterdir():
                if x.name in FILES:(target/x.name).write_bytes(w.read(x,32*1024*1024))
        ws=Workspace(stage);ws.check(dict(revision=0,lot=lot,reports=[]));ws.write(dict(revision=0,lot=lot,reports=[]));os.rename(stage,p)
    return Workspace(p)

class Workspace:
    def __init__(self,path):self.path=Path(path).absolute()
    def folders(self):
        root=self.path/'sources'
        if root.is_symlink():raise ValueError('Niedozwolone dowiązanie')
        fs=sorted(root.iterdir())
        if any(f.is_symlink() or not f.is_dir() or not re.fullmatch('[a-f0-9]{64}',f.name) for f in fs):raise ValueError('Nieprawidłowe źródło')
        return fs
    def check(self,s):
        if set(s)!={'revision','lot','reports'} or type(s['revision']) is not int or s['revision']<0 or not isinstance(s['reports'],list) or len(s['reports'])>100:raise ValueError('Nieprawidłowa wersja projektu')
        w.verify_sources(s['lot'],self.folders()); seen=set()
        for r in s['reports']:
            if r['sku'] in seen or r!=w.report(s['lot'],r['sku'],r['raw'],r['selected'],True):raise ValueError('Nieprawidłowy lub nieaktualny raport')
            seen.add(r['sku'])
        return s
    def versions(self):
        root=self.path/'revisions'
        if root.is_symlink():raise ValueError('Niedozwolone dowiązanie')
        ps=sorted(root.glob('*.json'))
        if not ps or any(p.name!=f'{i:08d}.json' or p.is_symlink() for i,p in enumerate(ps)):raise ValueError('Brak ciągłości wersji')
        return ps
    def load(self):
        ps=self.versions();s=w.load(w.read(ps[-1],64*1024*1024),64*1024*1024)
        if s['revision']!=len(ps)-1:raise ValueError('Niespójna rewizja')
        return self.check(s)
    def write(self,s):
        dest=self.path/'revisions'/f"{s['revision']:08d}.json";b=encode(s)
        if len(b)>64*1024*1024:raise ValueError('Za duża wersja projektu')
        fd,tmp=tempfile.mkstemp(dir=dest.parent,prefix='.save-')
        try:
            with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
            os.link(tmp,dest)
        finally:os.unlink(tmp)
    @contextmanager
    def lock(self):
        fd=os.open(self.path/'.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'rb') as f:
            fcntl.flock(f,fcntl.LOCK_EX);yield
    def change(self,revision,fn):
        with self.lock():
            s=self.load()
            if revision!=s['revision']:raise ValueError('Nieaktualny formularz. Odśwież panel.')
            next=copy.deepcopy(s);fn(next);next['revision']+=1;self.check(next);self.write(next);return next
    def edit(self,revision,id,fields,confirmed=False):
        if set(fields)!=set(w.FIELDS)|{'status','duplicate_of'}:raise ValueError('Niepełny formularz')
        if fields['status']!='pending' and confirmed is not True:raise ValueError('Potwierdź ręczną kontrolę')
        def apply(s):
            r=next((x for x in s['lot']['rows'] if x['id']==id),None)
            if r is None:raise ValueError('Nieznany obszar')
            if fields['casting']!=r['casting'] and not fields['evidence']:raise ValueError('Korekta nazwy wymaga notatki')
            r.update(fields)
        return self.change(revision,apply)
    def add_report(self,revision,sku,raw,selected,confirmed):
        def apply(s):
            if any(r['sku']==sku for r in s['reports']):raise ValueError('Najpierw usuń poprzedni raport')
            s['reports'].append(w.report(s['lot'],sku,raw,selected,confirmed))
        return self.change(revision,apply)
    def remove_report(self,revision,sku,confirmed):
        if confirmed is not True:raise ValueError('Potwierdź usunięcie raportu')
        def apply(s):
            n=len(s['reports']);s['reports']=[r for r in s['reports'] if r['sku']!=sku]
            if len(s['reports'])==n:raise ValueError('Nieznany raport')
        return self.change(revision,apply)
    def restore(self,revision,target,confirmed):
        if confirmed is not True or type(target) is not int or not 0<=target<revision:raise ValueError('Wybierz starszą wersję i potwierdź')
        def apply(s):
            old=w.load(w.read(self.versions()[target],64*1024*1024),64*1024*1024)
            if old['revision']!=target:raise ValueError('Niespójna wersja')
            self.check(old);s.update(lot=old['lot'],reports=old['reports'])
        return self.change(revision,apply)
    def forecast(self,s,params):
        if set(params)!=set(COST_FIELDS)|{'as_of','days','sell_percent','discount_percent'}:raise ValueError('Uzupełnij wszystkie założenia')
        return w.forecast(s['lot'],s['reports'],params['as_of'],Costs(**{k:params[k] for k in COST_FIELDS}),int(params['days']),params['sell_percent'],params['discount_percent'])
