"""Cross-check archived name catalog shards against their saved source indices."""
import csv,io,json,zipfile
from collections import Counter
from pathlib import Path
from .workflow import digest
from .sold_evidence_v59 import LEGACY
from preview_v15.name_match import compact

V25='JARVIS_HOT_WHEELS_WIKI_KATALOG_V25.zip'
V26='JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip'

def _read(path,version):
    path=Path(path)
    if path.stat().st_size>4_000_000:raise ValueError('Catalog archive limit')
    raw=path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist(); expected={'README.txt','report.json', 'source_index.csv','wiki_01.json','wiki_02.json'} if version==25 else {'README.txt','report.json','scope_index.csv','classic_01.json'}
        if set(names)!=expected or len(names)!=len(expected) or sum(i.file_size for i in z.infolist())>5_000_000 or z.testzip() is not None:raise ValueError('Catalog archive layout')
        report=json.loads(z.read('report.json'));index=list(csv.DictReader(io.StringIO(z.read('source_index.csv' if version==25 else 'scope_index.csv').decode('utf-8-sig')),strict=True))
        shards=[n for n in names if n.endswith('.json') and n!='report.json'];rows=[]
        for n in shards:
            part=json.loads(z.read(n))
            if not isinstance(part,list):raise ValueError('Shard format')
            rows.extend(part)
    by={}
    for r in index:
        if not isinstance(r.get('source'),str) or r['source'] in by or not r['source'].startswith('https://hotwheels.fandom.com/wiki/') or not r['source'].endswith('?oldid='+r['revision']):raise ValueError('Source index conflict')
        by[r['source']]=r
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!={'name','source'} or not isinstance(r['name'],str) or not compact(r['name']) or r['source'] not in by or r['source'] in seen or by[r['source']]['name']!=r['name']:raise ValueError('Shard/index mismatch')
        if version==26 and by[r['source']]['status']!='eligible':raise ValueError('Ineligible shard row')
        seen.add(r['source'])
    count=len({compact(r['name']) for r in rows})
    if len(rows)!=report['import_rows'] or len(index)!=report['casting_pages' if version==25 else 'source_entries'] or count!=report['distinct_normalized_import_names' if version==25 else 'unique_import_names']:raise ValueError('Report count mismatch')
    if version==26:
        counts=Counter(r['status'] for r in index)
        if dict(counts)!=report['classification'] or counts['eligible']-len(rows)!=report['eligible_short_names_excluded']:raise ValueError('Scope counts mismatch')
    return dict(sha256=digest(raw),index=by,rows=seen,report=report,unique=count)

def audit(root):
    root=Path(root);a=_read(root/V25,25);b=_read(root/V26,26)
    if a['report']['source_sha256']!=b['report']['source_sha256'] or a['index'].keys()!=b['index'].keys() or any(any(r[k]!=b['index'][s][k] for k in ('name','title','revision','source')) for s,r in a['index'].items()) or not b['rows']<=a['rows']:raise ValueError('Catalog lineage mismatch')
    return dict(v25_archive_sha256=a['sha256'],v26_archive_sha256=b['sha256'],source_index_rows=len(a['index']),v25_import_rows=len(a['rows']),v25_unique_names=a['unique'],v26_import_rows=len(b['rows']),v26_unique_names=b['unique'],scope_counts=b['report']['classification'],source_dump_verified=False,scale_independently_verified=False,variant_prices_present=False,live_actions=False)
