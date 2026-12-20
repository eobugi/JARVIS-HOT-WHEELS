"""Explicit local CSV summary of verified catalog search; no raw sale evidence."""
import csv,io,os
from pathlib import Path
from .catalog_search_v170 import search
from .monitor_config_v140 import private_dir

FIELDS=('tryb','id_oferty','tytul','zapisano','liczba_sztuk','licytacja_cent','dostawa_cent','suma_cent','najwiecej_wycenionych','liczba_analiz','id_zapisu')

def safe_text(s):
    # Spreadsheet formula injection guard, including leading whitespace/control characters.
    s=str(s).replace('\r',' ').replace('\n',' ').replace('\t',' ')
    return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s

def export(root,path,*,consent=False,**filters):
    if consent is not True:raise ValueError('Explicit export approval required')
    data=search(root,**filters)
    if not data['ok']:raise ValueError('Catalog integrity errors; export blocked')
    path=Path(path);private_dir(path.parent)
    if path.parent.resolve()==Path(root).resolve():raise ValueError('Output must be outside record store')
    buf=io.StringIO(newline='');w=csv.writer(buf,delimiter=';',lineterminator='\r\n');w.writerow(FIELDS)
    for r in data['rows']:
        w.writerow([safe_text(r['mode']),safe_text(r['listing_id']),safe_text(r['title']),safe_text(r['frozen_at']),r['quantity'],r['bid_cents'],r['shipping_cents'],r['total_cents'],r['best_priced'],len(r['analyses']),r['snapshot']])
    payload=buf.getvalue().encode('utf-8-sig')
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
    return {'exported':data['matched'],'historical_only':True,'live_actions':False}
