"""Read-only name candidate retrieval from the original V25/V26 ZIPs.
A name match is not visual identity, variant or a permission to value a car.
"""
import json, re, unicodedata, zipfile
from collections import defaultdict
from pathlib import Path
from rapidfuzz import fuzz, process


def normalize(text):
    return ' '.join(re.findall(r'[a-z0-9]+', unicodedata.normalize('NFKD', text).casefold()))


def load_catalog(v25, v26):
    index = defaultdict(dict)
    for tag, path, members in [('V25', v25, ('wiki_01.json','wiki_02.json')), ('V26', v26, ('classic_01.json',))]:
        with zipfile.ZipFile(path) as archive:
            for member in members:
                info = archive.getinfo(member)
                if info.file_size > 5_000_000:
                    raise ValueError('catalog member too large')
                rows = json.loads(archive.read(info))
                if not isinstance(rows,list): raise ValueError('invalid rows')
                for row in rows:
                    key = normalize(row['name'])
                    if not key or not row['source'].startswith('https://hotwheels.fandom.com/wiki/'):
                        raise ValueError('invalid catalog row')
                    entry = index[key].setdefault((row['name'],row['source']),set())
                    entry.add(tag)
    return {key:[{'name':name,'source':source,'catalogs':sorted(tags)} for (name,source),tags in sorted(entries.items())] for key,entries in index.items()}


def candidates(text, index):
    query = normalize(text)
    words = query.split()
    if len(query.replace(' ','')) < 6: return []
    windows = {' '.join(words[i:j]) for i in range(len(words)) for j in range(i+1,min(len(words),i+9)+1) if len(''.join(words[i:j]))>=6}
    matches = {}
    for window in windows:
        if window in index:
            matches[window] = (100.,window)
        # Avoid short, generic fragments and large length mismatches.
        for key, score, _ in process.extract(window, index.keys(), scorer=fuzz.ratio, score_cutoff=78, limit=5):
            if len(window.replace(' ','')) < 9 or len(key.replace(' ',''))<9: continue
            if score>matches.get(key,(0,''))[0]: matches[key]=(score,window)
    results=[]
    for key,(score,window) in sorted(matches.items(), key=lambda item:(-item[1][0],-len(item[0]),item[0]))[:5]:
        results.append({'normalized_name':key,'score':round(score,2),'matched_ocr':window,'sources':index[key],'exact_text':score==100.0})
    return results


def analyze(rows,index):
    return [dict(row,catalog_candidates=candidates(row['ocr_text'],index),confirmed=False,valuation_allowed=False) for row in rows]

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('v25'); p.add_argument('v26'); p.add_argument('ocr_json'); a=p.parse_args()
    index=load_catalog(a.v25,a.v26)
    print(json.dumps({'unique_normalized_names':len(index),'regions':analyze(json.loads(Path(a.ocr_json).read_text()),index)},ensure_ascii=False,indent=2))
