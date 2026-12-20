"""Fixed offline menu. Live acceptance actions are instructions, never dispatched here."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Route:
    key: str
    label: str
    requirements: tuple[str, ...] = ()
    guidance_only: bool = False

ROUTES = (
    Route('m1','Odbiór M1: alarm iPhone, następnie eBay DE',guidance_only=True),
    Route('demo','Symulacja alarmów (bez sieci)'),
    Route('preflight','Sprawdzenie plików potrzebnych do odbioru'),
    Route('overview','Przegląd lokalnego stanu'),
    Route('alarms','Historia alarmów',('config','alarm_dir')),
    Route('captures','Stan odczytów aukcji',('config','state_dir')),
    Route('catalog','Wyszukiwanie zapisanych kolekcji',('repo',)),
)

def route(key):
    for r in ROUTES:
        if r.key == key:
            return r
    raise ValueError('Nieznana opcja')

def missing(key, paths):
    return [p for p in route(key).requirements if not paths.get(p)]

def menu_text():
    return '\n'.join(f'{i}. {r.label}' for i,r in enumerate(ROUTES,1))+'\n0. Zakończ'

def choose(value):
    if not isinstance(value,str):raise ValueError('Nieznana opcja')
    if value.strip()=='0':return None
    if value.strip() in [str(i) for i in range(1,len(ROUTES)+1)]:return ROUTES[int(value.strip())-1].key
    raise ValueError('Nieznana opcja')
