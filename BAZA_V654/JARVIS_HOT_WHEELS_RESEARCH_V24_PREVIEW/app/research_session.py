"""Resumable offline research on unowned collections, with replay of source evidence."""
from datetime import date
from copy import deepcopy
from . import unowned_lot as u
from .profit import Costs

SCHEMA='jarvis-research-session-v1'
LIMIT=2_000_000

def start(lot,confirmed):
    tasks=u.queue(lot,confirmed)
    if not tasks:raise ValueError('Brak potwierdzonych wariantów do badania')
    return dict(schema=SCHEMA,lot=deepcopy(lot),reports={},deferred={})

def validate(s):
    if not isinstance(s,dict) or set(s)!={'schema','lot','reports','deferred'} or s['schema']!=SCHEMA:raise ValueError('Nieprawidłowa sesja')
    tasks={t['identity']:t for t in u.queue(s['lot'],True)}
    if not tasks:raise ValueError('Brak zadań')
    for key in ('reports','deferred'):
        if not isinstance(s[key],dict) or not set(s[key])<=set(tasks):raise ValueError('Nieznane zadanie w sesji')
    if set(s['reports'])&set(s['deferred']):raise ValueError('Sprzeczne statusy')
    if len(u.encode(s))>LIMIT:raise ValueError('Sesja przekracza limit 2 MB; zachowaj dotychczasowe raporty osobno')
    for k,reason in s['deferred'].items():
        if not u.text(reason,500):raise ValueError('Brak powodu odłożenia')
    for k,r in s['reports'].items():
        if not isinstance(r,dict) or set(r)!={'schema','identity','sku','raw','selected','review'} or r['identity']!=k or r['sku']!=tasks[k]['sku']:raise ValueError('Raport nie pasuje do zadania')
        if u.report(s['lot'],r['sku'],r['raw'],r['selected'],True)!=r:raise ValueError('Raport zmieniony lub niespójny')
    return tasks

def load(blob):
    s=u.load(blob,LIMIT);validate(s);return s

def export(s):
    validate(s);return u.encode(s)

def blobs(s):
    validate(s);return [u.encode(r) for r in s['reports'].values()]

def overview(s,as_of):
    tasks=validate(s);v=u.valuation(s['lot'],blobs(s),as_of,True)
    by={r['sku']:r for r in v['rows']};out=[]
    for k,t in tasks.items():
        r=by[t['sku']];status='ready' if r['estimate'] is not None else 'needs_review' if k in s['reports'] else 'deferred' if k in s['deferred'] else 'pending'
        out.append(dict(t,status=status,estimate=r['estimate'],reason=s['deferred'].get(k,r['reason'])))
    # Pending work first, largest physical group first, original order for ties.
    todo=sorted((t for t in out if t['status']=='pending'),key=lambda t:-t['quantity'])
    return dict(tasks=out,next=todo[0] if todo else None,coverage=v)

def preview(s,key,raw):
    tasks=validate(s)
    if key not in tasks:raise ValueError('Nieznane zadanie')
    return u.research(s['lot'],tasks[key]['sku'],raw)

def record(s,key,raw,selected,confirmed,replace=False):
    tasks=validate(s)
    if key not in tasks:raise ValueError('Nieznane zadanie')
    if key in s['reports'] and replace is not True:raise ValueError('Jawnie potwierdź wymianę raportu')
    report=u.report(s['lot'],tasks[key]['sku'],raw,selected,confirmed)
    new=deepcopy(s);new['reports'][key]=report;new['deferred'].pop(key,None);validate(new);return new

def defer(s,key,reason):
    tasks=validate(s)
    if key not in tasks or key in s['reports']:raise ValueError('Nie można odłożyć zapisanego raportu')
    if not u.text(reason,500):raise ValueError('Podaj powód odłożenia')
    new=deepcopy(s);new['deferred'][key]=reason;validate(new);return new

def reopen(s,key,confirmed):
    validate(s)
    if confirmed is not True or key not in s['deferred']:raise ValueError('Potwierdź wznowienie odłożonego zadania')
    new=deepcopy(s);del new['deferred'][key];return new

def forecast(s,as_of,confirmed,costs,days,sell,discount):
    return u.forecast(s['lot'],blobs(s),as_of,confirmed,costs,days,sell,discount)

def correction(s,lot,confirmed):
    """Reconcile a corrected sheet without carrying prices across identities."""
    old=validate(s)
    if confirmed is not True:raise ValueError('Potwierdź poprawione warianty i stan')
    u.validate(lot)
    before={r['id']:r for r in s['lot']['rows']}
    after={r['id']:r for r in lot['rows']}
    if set(before)!=set(after):raise ValueError('Korekta musi zachować wszystkie wycinki; oznacz wykluczenia zamiast usuwać')
    for key in before:
        if any(before[key][f]!=after[key][f] for f in ('ocr_model','ocr_series','candidate_codes')):raise ValueError('Nie zmieniaj oryginalnego OCR')
    new=start(lot,True);tasks=validate(new);changes=[]
    for key,r in s['reports'].items():
        if key not in tasks:
            changes.append(dict(identity=key,action='removed_report',code=old[key]['code']));continue
        new['reports'][key]=u.report(lot,tasks[key]['sku'],r['raw'],r['selected'],True)
        changes.append(dict(identity=key,action='retained_report',code=tasks[key]['code']))
    for key,reason in s['deferred'].items():
        if key in tasks:new['deferred'][key]=reason
    for key,t in tasks.items():
        if key not in old:changes.append(dict(identity=key,action='new_task',code=t['code']))
    validate(new);return new,changes

def discard(s,key,confirmed):
    validate(s)
    if confirmed is not True or key not in s['reports']:raise ValueError('Potwierdź odłączenie zapisanego raportu')
    new=deepcopy(s);del new['reports'][key];validate(new);return new

def compare(s,key,raw,selected,as_of,confirmed):
    """Preview replacement without modifying the session or summing overlapping sales."""
    tasks=validate(s)
    if key not in s['reports']:raise ValueError('Brak poprzedniego raportu')
    proposed=record(s,key,raw,selected,confirmed,True)
    a=overview(s,as_of);b=overview(proposed,as_of)
    def pick(x):return next(t for t in x['tasks'] if t['identity']==key)
    old,new=s['reports'][key]['review'],proposed['reports'][key]['review']
    from .product_research_review import fingerprint
    overlap=len({fingerprint(x) for x in old['rows']}&{fingerprint(x) for x in new['rows']})
    return dict(previous=pick(a),proposed=pick(b),previous_scope=old['scope'],proposed_scope=new['scope'],overlap=overlap,previous_subtotal=a['coverage']['subtotal'],proposed_subtotal=b['coverage']['subtotal'],verified=False)

def export_tasks(s,as_of):
    import csv,io
    r=overview(s,as_of)
    def safe(x):
        x=str(x if x is not None else '')
        return "'"+x if x.lstrip().startswith(('=','+','-','@')) or x.startswith(('\t','\n','\r')) else x
    f=io.StringIO();w=csv.writer(f,delimiter=';');w.writerow(['Model','Kod','Wariant','Kolor','Stan','Sztuki','Status','EUR / szt. (szacunek)','Powód','Fraza','Data odniesienia'])
    for t in r['tasks']:w.writerow([safe(t[k]) for k in ('model','code','variant','color','condition','quantity','status','estimate','reason','query')]+[as_of])
    return f.getvalue().encode('utf-8-sig')
