from .colour_v451 import describe,match
from .library_v449 import prepare,compare
from PIL import Image
from io import BytesIO

def pixels(im):
    from hashlib import sha256
    return sha256(str(im.size).encode()+im.convert('RGB').tobytes()).digest()

def compile_bank(records):
    records=list(records)
    old=prepare(records,None)
    bank=[]
    for record,entry in zip(records,old):
        with Image.open(BytesIO(record['image'])) as im:
            bank.append((entry,describe(im),record.get('parent_sha256'),pixels(im)))
    return bank

def retrieve(crop,bank,parent,text=''):
    if not parent:raise ValueError('Query provenance required')
    features=describe(crop)
    fingerprint=pixels(crop)
    rows={}
    for entry,desc,origin,key in bank:
        if not origin or origin==parent or key==fingerprint:continue
        row=compare(crop,[entry],text)['candidates']
        if not row:continue
        item=row[0]
        item['appearance']=match(features,desc)
        item['fusion']=.7*item['appearance']+.3*item['score']
        name=item['variant'].strip().casefold()
        if name not in rows or rows[name]['fusion']<item['fusion']:rows[name]=item
    order=sorted(rows.values(),key=lambda x:(-x['fusion'],x['variant']))
    lead=order[0]['fusion']-order[1]['fusion'] if len(order)>1 else 0
    strong=bool(order and order[0]['fusion']>=.78 and lead>=.08 and order[0]['reviewed'])
    return dict(candidates=order[:5],margin=lead,state='proposal' if strong else 'uncertain',
                confirmed=False,valuation_allowed=False)
