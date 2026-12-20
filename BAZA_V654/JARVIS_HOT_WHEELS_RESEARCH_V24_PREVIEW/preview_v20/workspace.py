"""V20 additions: immutable original evidence, manual boxes, named scenario snapshots."""
import copy,json,os,re,shutil,tempfile
from pathlib import Path
from hashlib import sha256
from decimal import Decimal
from preview_v19.workspace import Workspace as Old,encode,create as old_create
from preview_v18 import workflow as w
from preview_v16.layout_labels import box_valid

MARK='V20: ręcznie dodany obszar; brak OCR'

def clone(source,destination):
    src=Old(source);dest=Path(destination).absolute()
    if dest.exists() or dest.is_symlink():raise ValueError('Katalog docelowy już istnieje')
    with src.lock(),tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        src.load()
        for root in (src.path/'sources',src.path/'revisions'):
            if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in root.rglob('*')):raise ValueError('Niedozwolony element kopii')
        for i,p in enumerate(src.versions()):
            state=src.check(w.load(w.read(p,64*1024*1024),64*1024*1024))
            if state['revision']!=i:raise ValueError('Niespójna rewizja')
        target=Path(tmp)/'copy';target.mkdir();shutil.copytree(src.path/'sources',target/'sources');shutil.copytree(src.path/'revisions',target/'revisions')
        (target/'scenarios').mkdir();Workspace(target).load();os.rename(target,dest)
    return Workspace(dest)

def create(path,folders,quantity):
    p=Path(path).absolute()
    with tempfile.TemporaryDirectory(dir=p.parent) as tmp:
        old=Path(tmp)/'old';old_create(old,folders,quantity);return clone(old,p)

def overlap(a,b):
    area=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return area/min((a[2]-a[0])*(a[3]-a[1]),(b[2]-b[0])*(b[3]-b[1]))

def centered(x,y,width,height,wp,hp):
    if not (0<=x<width and 0<=y<height and 1<=wp<=100 and 1<=hp<=100):raise ValueError('Współrzędne poza zdjęciem lub rozmiar poza zakresem')
    cx=x/width;cy=y/height;dx=wp/200;dy=hp/200
    return [round(max(0,cx-dx),6),round(max(0,cy-dy),6),round(min(1,cx+dx),6),round(min(1,cy+dy),6)]

class Workspace(Old):
    def check(self,s):
        lot=s['lot'];w.validate_lot(lot);fresh=w.intake(self.folders(),lot['declared_quantity']);base={r['id'] for r in fresh['rows']}
        original=copy.deepcopy(s);original['lot']['rows']=[r for r in lot['rows'] if r['id'] in base]
        # Original source verification must not depend on newly added duplicate targets.
        for r in original['lot']['rows']:
            if r['status']=='duplicate' and r['duplicate_of'] not in base:r['status']='pending';r['duplicate_of']=''
        w.verify_sources(original['lot'],self.folders())
        for r in lot['rows']:
            if r['id'] not in base and (not re.fullmatch(r['photo'][:16]+r'-M\d{4}',r['id']) or r['name_note']!=MARK or r['name_decision']!='pending' or r['reviewed_name']):raise ValueError('Nieprawidłowy ręczny obszar V20')
        if set(s)!={'revision','lot','reports'} or type(s['revision']) is not int or s['revision']<0 or not isinstance(s['reports'],list) or len(s['reports'])>100:raise ValueError('Nieprawidłowa wersja projektu')
        seen=set()
        for r in s['reports']:
            if r['sku'] in seen or r!=w.report(lot,r['sku'],r['raw'],r['selected'],True):raise ValueError('Nieprawidłowy raport')
            seen.add(r['sku'])
        return s
    def add_box(self,revision,photo,box,confirm=False,overlap_confirm=False):
        if confirm is not True or not isinstance(box,list) or not box_valid(box) or any(type(x) not in (int,float) for x in box):raise ValueError('Potwierdź prawidłowy obszar')
        def apply(s):
            lot=s['lot'];rows=lot['rows']
            if photo not in {x['photo'] for x in lot['source_evidence']}:raise ValueError('Nieznane zdjęcie')
            same=[r for r in rows if r['photo']==photo]
            if any(r['box']==box for r in same):raise ValueError('Identyczny obszar już istnieje')
            if any(overlap(r['box'],box)>=.65 for r in same) and overlap_confirm is not True:raise ValueError('Obszar nakłada się na istniejący; sprawdź i potwierdź')
            used={r['id'] for r in rows};id=next(photo[:16]+f'-M{i:04d}' for i in range(1,10000) if photo[:16]+f'-M{i:04d}' not in used)
            rows.append(dict(id=id,photo=photo,box=box,reviewed_name='',name_decision='pending',name_note=MARK,status='pending',duplicate_of='',**dict.fromkeys(w.FIELDS,'')))
        return self.change(revision,apply)
    def quantity(self,revision,quantity,confirm=False):
        if confirm is not True:raise ValueError('Potwierdź deklarację sprzedawcy')
        return self.change(revision,lambda s:s['lot'].update(declared_quantity=quantity))
    def snapshot(self,revision):
        ps=self.versions()
        if type(revision) is not int or not 0<=revision<len(ps):raise ValueError('Nieznana rewizja')
        b=w.read(ps[revision],64*1024*1024);s=w.load(b,64*1024*1024)
        if s['revision']!=revision:raise ValueError('Niespójna rewizja')
        return self.check(s),sha256(b).hexdigest()
    def scenario_dir(self):
        p=self.path/'scenarios'
        if p.is_symlink() or not p.is_dir():raise ValueError('Brak katalogu scenariuszy V20')
        return p
    def scenario(self,id):
        if not re.fullmatch(r'[a-f0-9]{64}',id):raise ValueError('Nieprawidłowy identyfikator')
        b=w.read(self.scenario_dir()/(id+'.json'),4*1024*1024)
        if sha256(b).hexdigest()!=id:raise ValueError('Zmieniony scenariusz')
        r=w.load(b,4*1024*1024)
        if set(r)!={'name','revision','revision_sha256','params','result'}:raise ValueError('Nieprawidłowy scenariusz')
        s,h=self.snapshot(r['revision'])
        if h!=r['revision_sha256'] or json.loads(encode(self.forecast(s,r['params'])))!=r['result']:raise ValueError('Zmieniona podstawa scenariusza')
        return dict(id=id,**r,stale=r['revision']!=self.load()['revision'])
    def save_scenario(self,revision,name,params):
        if not isinstance(name,str) or not name.strip() or len(name)>100 or any(ord(c)<32 for c in name):raise ValueError('Podaj nazwę scenariusza')
        with self.lock():
            if self.load()['revision']!=revision:raise ValueError('Nieaktualny formularz')
            s,h=self.snapshot(revision);result=self.forecast(s,params);b=encode(dict(name=name.strip(),revision=revision,revision_sha256=h,params=params,result=result));id=sha256(b).hexdigest();dest=self.scenario_dir()/(id+'.json')
            if dest.exists():return self.scenario(id)
            if len(list(self.scenario_dir().glob('*.json')))>=100:raise ValueError('Limit 100 scenariuszy')
            fd,tmp=tempfile.mkstemp(dir=dest.parent)
            try:
                with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
                os.link(tmp,dest)
            finally:os.unlink(tmp)
            return self.scenario(id)
    def scenarios(self):return [self.scenario(p.stem) for p in sorted(self.scenario_dir().glob('*.json'))]

def compare(items):
    if not 1<=len(items)<=30:raise ValueError('Porównaj od 1 do 30 scenariuszy')
    out=[];seen=set()
    for ws,id in items:
        key=(ws.path.resolve(),id)
        if key in seen:raise ValueError('Powtórzony scenariusz')
        seen.add(key);r=ws.scenario(id);v=r['result']['coverage'];f=r['result']['forecast']
        out.append(dict(project=ws.path.name,name=r['name'],id=id,revision=r['revision'],stale=r['stale'],as_of=r['params']['as_of'],days=f['days'],declared=v['declared_quantity'],priced=v['priced'],coverage_complete=v['complete'],purchase=f['purchase_eur'],gross=f['gross_eur'],profit=f['profit_before_tax_eur'],full_ceiling=r['result']['full_ceiling_eur'],sell_percent=r['params']['sell_percent'],discount_percent=r['params']['discount_percent'],verified=False))
    return dict(rows=out,comparable_horizon=len({(x['as_of'],x['days']) for x in out})==1,ranking=None,verified=False,warning='Różne założenia i pokrycie cenami; bez automatycznego rankingu lub rekomendacji.')
