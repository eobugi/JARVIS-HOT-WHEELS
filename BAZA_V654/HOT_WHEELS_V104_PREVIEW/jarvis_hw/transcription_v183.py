"""Explicit human transcriptions kept separate from machine OCR and approval."""
from .label_enhance_v182 import verify
import unicodedata

def strict_text(text):
    return " ".join(unicodedata.normalize("NFC",text).casefold().split())
from .workflow import digest,read_input
from .transfer import encoded
from .evidence import FLAGS


def review(blob,report,folder,decision,catalog):
    b=verify(blob,report,folder)
    if set(decision)!={'schema','bundle_sha256','reviewer_note','rows'} or decision['schema']!='jarvis-human-transcription-v183' or decision['bundle_sha256']!=digest(encoded(b)):raise ValueError('Wrong review bundle')
    note=decision['reviewer_note'];rows=decision['rows']
    if not isinstance(note,str) or not 1<=len(note.strip())<=500 or not isinstance(rows,list):raise ValueError('Missing reviewer note')
    expected={r['id'] for r in b['plan']['selected']};seen=set();out=[]
    for row in rows:
        if set(row)!={'id','state','text'} or row['id'] not in expected or row['id'] in seen:raise ValueError('Invalid/duplicate review row')
        seen.add(row['id']);text=row['text'];state=row['state']
        if state not in ('readable','unreadable','not_label','unreviewed'):raise ValueError('Invalid review state')
        if state=='readable':
            if not isinstance(text,str) or not 1<=len(text.strip())<=200 or any(ord(c)<32 for c in text):raise ValueError('Invalid transcription')
        elif text is not None:raise ValueError('Unexpected transcription')
        # Exact text match (NFC, case and whitespace) only; no fuzzy guess or catalogue-based substitution.
        matches=[]
        if state=='readable':
            matches=[dict(name=x['name'],scope='eligible' if x['eligible'] else 'excluded') for x in catalog.names.values() if strict_text(x['name'])==strict_text(text)]
        out.append(dict(id=row['id'],state=state,text=text,exact_catalog_options=sorted(matches,key=lambda x:(x['name'],x['scope'])),confirmed=False))
    if seen!=expected:raise ValueError('Review must account for every selected row')
    return dict(schema='jarvis-human-transcription-result-v183',source_sha256=digest(blob),bundle_sha256=digest(encoded(b)),decision_sha256=digest(encoded(decision)),reviewer_note=note,rows=out,human_claim_only=True,automatic_promotion=False,native_ocr_executed=False,**FLAGS)
