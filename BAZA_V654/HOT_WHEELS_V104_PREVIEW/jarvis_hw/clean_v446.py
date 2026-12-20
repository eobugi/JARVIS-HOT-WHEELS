import re,unicodedata,math
from collections import Counter

def filter_words(observations):
    accepted=[]
    rejected=Counter()
    for obs in observations:
        text=unicodedata.normalize('NFKC',obs['text']).strip()
        confidence=obs.get('confidence')
        if type(confidence) not in (int,float) or not math.isfinite(confidence) or not .65<=confidence<=1:
            rejected['confidence']+=1
        elif not re.fullmatch(r"[\w ./'&+()-]{1,80}",text) or len(re.sub(r'[^A-Za-z0-9]','',text))<3:
            rejected['format']+=1
        elif text.casefold() in ('hot wheels','hotwheels','mattel'):
            rejected['brand']+=1
        elif text.casefold() not in [s.casefold() for s in accepted]:
            accepted.append(text)
    return ' '.join(accepted)[:200],dict(rejected)
