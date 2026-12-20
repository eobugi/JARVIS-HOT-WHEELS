"""Polish read-only operator status. No credentials, network or alarm sending."""
import argparse,json,sqlite3
from pathlib import Path
from contextlib import closing
from .monitor_config_v140 import load,validate,private_dir,private_file
from .attempt_status_v141 import inspect,public_status
from .durable_schedule_v143 import APP_ID as SCHEDULE_ID
from .one_shot_receipt_v142 import APP_ID as RECEIPT_ID
from .auction_watch_v119 import timestamp

LABELS={'accepted':'Przyjęty przez usługę, odbiór niepotwierdzony','sending':'Próba rozpoczęta, wynik nieznany','unknown':'Wynik nieznany','failed':'Niepowodzenie','acknowledged':'Potwierdzenie usługi','expired':'Wygasł','pending':'Oczekuje','reserved':'Odczyt rozpoczęty','received':'Odczyt przyjęty','unavailable':'Źródło niedostępne'}

def journal_rows(path,app,sql):
    if not path.exists() and not path.is_symlink():return []
    private_file(path)
    with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA application_id').fetchone()[0]!=app or db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Invalid journal')
        return db.execute(sql).fetchall()

def status(cfg,state_dir):
    key=validate(cfg);d=private_dir(state_dir);ledger=d/'one_shot.sqlite'
    attempts=public_status(ledger) if ledger.exists() or ledger.is_symlink() else []
    receipts=journal_rows(d/'receipts.sqlite',RECEIPT_ID,'SELECT listing,approval,receipt,polled,state FROM receipts ORDER BY listing')
    urgent={x['listing']:x for x in inspect(ledger) if x['priority']=='urgent' and x['state']=='accepted'} if ledger.exists() else {}
    for i,approval,receipt,t,s in receipts:
        a=urgent.get(i)
        if not a or a['approval']!=approval or a['provider_id']!=receipt or timestamp(t)<timestamp(a['at']):raise ValueError('Receipt does not match attempt')
    schedule=journal_rows(d/'schedule.sqlite',SCHEDULE_ID,'SELECT config,started,stopped FROM schedule')
    reads=journal_rows(d/'schedule.sqlite',SCHEDULE_ID,'SELECT n,at,state FROM reads ORDER BY n')
    for a in attempts:a['opis']=LABELS[a['state']]
    for _,_,_,t,s in receipts:
        timestamp(t)
        if s not in ('unknown','pending','acknowledged','expired'):raise ValueError('Invalid receipt state')
    for _,t,s in reads:
        timestamp(t)
        if s not in ('reserved','received','unavailable'):raise ValueError('Invalid read state')
    return {'tryb':'ODCZYT LOKALNY','profil_sha256':key,'zapytanie':cfg['query'],'proby':attempts,'potwierdzenia':[{'aukcja':i,'czas':t,'stan':s,'opis':LABELS[s]} for i,_,_,t,s in receipts],'harmonogram':{'istnieje':bool(schedule),'zgodny_profil':bool(schedule and schedule[0][0]==key),'zatrzymany':bool(schedule and schedule[0][2]),'odczyty':[{'nr':i,'czas':t,'stan':s,'opis':LABELS[s]} for i,t,s in reads]},'M1':'Najpierw rzeczywisty test alarmów V129 na iPhonie, potem eBay DE, następnie V139.','siec':False,'wysylka':False}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',required=True);p.add_argument('--state-dir',required=True);a=p.parse_args(argv)
    try:print(json.dumps(status(load(a.config),a.state_dir),ensure_ascii=False,indent=2));return 0
    except (ValueError,OSError,sqlite3.Error,AssertionError,TypeError,KeyError):print(json.dumps({'stan':'blad_lokalnych_danych','siec':False,'wysylka':False}));return 1
if __name__=='__main__':raise SystemExit(main())
