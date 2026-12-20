"""Research worksheet for unowned lots; preserve unresolved regions and separate photos."""
from .research_workbench import queries
from .group_review import review
import csv,io,re


def sheet(report):
    if not isinstance(report,dict) or report.get('schema')!='jarvis-group-ocr-v1' or report.get('verified') is not False:raise ValueError('Oczekiwany raport kandydatów')
    source=report.get('source_sha256','');rows=report.get('rows');out=[];seen=set()
    if not isinstance(source,str) or not re.fullmatch('[a-f0-9]{64}',source) or not isinstance(rows,list) or not 1<=len(rows)<=40:raise ValueError('Nieprawidłowy raport')
    for r in rows:
        n=r['file'];name=r['name'];series=r['series']
        if not re.fullmatch(r'R\d{2}C\d{2}\.png',n) or n in seen or r.get('confirmed') is not False or any(not isinstance(x,str) or len(x)>180 for x in (name,series)):raise ValueError('Nieprawidłowy kandydat')
        seen.add(n)
        q=queries(name,series,'','','','') if name else []
        out.append(dict(region=n,source_sha256=source,model=name,series=series,query=q[0]['query'] if q else '',active=q[0]['active'] if q else '',sold=q[0]['sold'] if q else '',candidate_codes=', '.join(r['candidate_codes']),status='Sprawdź wariant i fizyczną sztukę' if q else 'Brak nazwy; sprawdź zdjęcie'))
    return out


def csv_bytes(rows):
    def safe(x):
        x=str(x);return "'"+x if x.lstrip().startswith(('=','+','-','@')) or x.startswith(('\r','\n','\t')) else x
    keys=('region','source_sha256','model','series','candidate_codes','query','active','sold','status');f=io.StringIO();w=csv.writer(f,delimiter=';');w.writerow(keys)
    for r in rows:w.writerow([safe(r[k]) for k in keys])
    return f.getvalue().encode('utf-8-sig')
