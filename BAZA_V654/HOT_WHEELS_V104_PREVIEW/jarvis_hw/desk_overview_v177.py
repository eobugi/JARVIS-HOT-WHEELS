"""Independent, read-only summary; missing sources never count as zero or ready."""
import sqlite3
from .monitor_config_v140 import load
from .monitor_operator_v144 import status as alarm_status
from .capture_operator_v149 import status as capture_status, now
from .catalog_search_v170 import search
from .m1_preflight_v176 import preflight

ERRORS=(ValueError,OSError,TypeError,KeyError,AttributeError,sqlite3.Error,OverflowError,RecursionError)

def section(present,run):
    if not present:return {'stan':'nie_skonfigurowano'}
    try:return run()
    except ERRORS:return {'stan':'blad_lokalnych_danych'}

def overview(root,paths,*,clock=now):
    def alarms():
        r=alarm_status(load(paths['config']),paths['alarm_dir']);return {'stan':'odczytano','proby':len(r['proby']),'potwierdzenia':len(r['potwierdzenia']),'harmonogram_istnieje':r['harmonogram']['istnieje']}
    def captures():
        r=capture_status(load(paths['config']),paths['state_dir'],clock());return {'stan':'odczytano' if r['spojnosc'] else 'blad_integralnosci','odczyty':len(r['odczyty']),'nierozstrzygniety':r['nierozstrzygniety'],'zatrzymany':r['zatrzymany'],'zrodlo':r['zrodlo']}
    def catalog():
        r=search(paths['repo']);return {'stan':'odczytano' if r['ok'] else 'blad_integralnosci','snapshoty':r['verified_snapshots'],'analizy':r['verified_bundles'],'liczba_bledow':len(r['errors']),'historyczne':True}
    ready=preflight(root);present=bool(paths.get('config') and paths.get('state_dir'))
    return {'schema':'jarvis-desk-overview-v177','priorytet_M1':'Najpierw alarm iPhone, następnie eBay DE.','pliki_odbioru':{'stan':'zgodne' if ready['pliki_zgodne'] else 'niezweryfikowane','zakres':ready['zakres']},'alarmy':section(bool(paths.get('config') and paths.get('alarm_dir')),alarms),'odczyty':section(present,captures),'katalog':section(bool(paths.get('repo')),catalog),'siec':False,'wysylka':False,'odbior_fizyczny':'niezweryfikowany_tym_testem'}
