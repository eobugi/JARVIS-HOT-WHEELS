"""Fixed-reference exact text coverage, not model identification or full-photo accuracy."""
from .transcription_v183 import strict_text
from .label_enhance_v182 import MODES
from .label_reference import validate
from .workflow import digest
from .transfer import encoded
from .evidence import FLAGS,box_valid


def evaluate(blob,report,mapped,ref):
    validate(ref,report,blob)
    if mapped.get('schema')!='jarvis-crop-lines-v186' or mapped.get('source_sha256')!=digest(blob) or any(mapped.get(k) is not False for k in FLAGS):raise ValueError('Wrong OCR source')
    known={r['id'] for r in report['rows']};selected=mapped['selected_regions']
    if len(set(selected))!=len(selected) or not set(selected)<=known:raise ValueError('Invalid selection')
    assigned={m:{r['id']:[] for r in ref['rows']} for m in MODES};unassigned={m:0 for m in MODES};seen=set()
    for line in mapped['lines']:
        if line['id'] in seen or line['region'] not in selected or line['mode'] not in MODES or not box_valid(line['box']) or not isinstance(line['text'],str) or not line['text'].strip():raise ValueError('Invalid line')
        seen.add(line['id']);l,t,r,b=line['box'];x=(l+r)/2;y=(t+b)/2
        targets=[a['id'] for a in ref['rows'] if a['box'][0]<=x<=a['box'][2] and a['box'][1]<=y<=a['box'][3]]
        if len(targets)==1:assigned[line['mode']][targets[0]].append(line['text'])
        else:unassigned[line['mode']]+=1
    details=[]
    for a in ref['rows']:
        texts={m:sorted(set(assigned[m][a['id']])) for m in MODES};hits={m:any(strict_text(t)==strict_text(a['expected']) for t in texts[m]) for m in MODES}
        details.append(dict(id=a['id'],expected=a['expected'],texts=texts,hits=hits))
    return dict(schema='jarvis-crop-metrics-v187',source_sha256=digest(blob),reference_sha256=digest(encoded(ref)),mapped_sha256=digest(encoded(mapped)),labels=len(details),by_mode={m:dict(exact_labels=sum(x['hits'][m] for x in details),labels_with_text=sum(bool(x['texts'][m]) for x in details),unassigned_lines=unassigned[m]) for m in MODES},any_mode_exact=sum(any(x['hits'].values()) for x in details),details=details,kind='development',metric='full_line_exact_case_whitespace_NFC_unique_reference_center',independence_verified=False,recognition_accuracy_measured=False,automatic_promotion=False,**FLAGS)
