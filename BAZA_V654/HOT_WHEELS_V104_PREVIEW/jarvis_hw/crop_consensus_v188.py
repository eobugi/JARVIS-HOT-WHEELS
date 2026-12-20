"""Conservative exact catalogue lookup on crop text; transformations are not independent votes."""
from collections import defaultdict
from .transcription_v183 import strict_text
from .label_enhance_v182 import MODES
from .workflow import digest
from .transfer import encoded
from .evidence import FLAGS


def inspect(mapped,catalog):
    if mapped.get('schema')!='jarvis-crop-lines-v186' or any(mapped.get(k) is not False for k in FLAGS):raise ValueError('Unsafe mapped OCR')
    index=defaultdict(set)
    for item in catalog.names.values():
        for scope in ('eligible','excluded'):
            for record in item[scope]:index[strict_text(record['name'])].add((record['name'],scope))
    result=[]
    for region in mapped['selected_regions']:
        matches=defaultdict(set);observed=set()
        for line in mapped['lines']:
            if line['region']!=region:continue
            if line['mode'] not in MODES:raise ValueError('Invalid mode')
            observed.add(line['mode'])
            for name,scope in index.get(strict_text(line['text']),()):matches[(name,scope)].add(line['mode'])
        options=[dict(name=n,scope=s,modes=sorted(m)) for (n,s),m in sorted(matches.items())]
        state='no_exact_match' if not options else 'conflict' if len(options)>1 else 'review_only'
        result.append(dict(region=region,state=state,options=options,modes_with_text=sorted(observed),confirmed=False))
    return dict(schema='jarvis-crop-consensus-v188',mapped_sha256=digest(encoded(mapped)),rows=result,independent_votes=False,automatic_promotion=False,**FLAGS)
