"""Bundle existing pilot without altering or claiming verification of its sources."""
from pathlib import Path
from preview_v17.vocabulary import build
from preview_v15.name_match import compact
ROOT=Path(__file__).parent

def merge(paths=(),pilot=True):
    if len(paths)>10:raise ValueError('Maksymalnie 10 dodatkowych katalogów')
    groups={}
    for p in ([ROOT/'pilot_vocabulary.json'] if pilot else [])+list(paths)+[None]:
        for row in build(p):
            key=compact(row['name']);g=groups.setdefault(key,{'name':row['name'],'sources':[]})
            for source in row['sources']:
                if source not in g['sources']:g['sources'].append(source)
    if len(groups)>10000:raise ValueError('Limit 10000 unikalnych nazw')
    return sorted(groups.values(),key=lambda g:compact(g['name']))
