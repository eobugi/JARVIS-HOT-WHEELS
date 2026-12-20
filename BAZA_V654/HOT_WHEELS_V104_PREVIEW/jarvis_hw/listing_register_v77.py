"""Record an existing eBay listing only, using the reviewed V75 snapshot and V24 API."""
import re,json
from pathlib import Path
from . import draft_batch_v75
from .stock_verify_v72 import verify
from app.catalog import Catalog
from app.stock import Stock
from app.search import iso
from app.market_match import canonical_item
from .workflow import digest
from .transfer import encoded


def fields(obj, keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys.split()):raise ValueError('Unexpected fields')

def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}',value):raise ValueError('Invalid identifier')
    return value

def note(value):
    if not isinstance(value,str) or not value.strip() or len(value)>1000:raise ValueError('Evidence note required')
    return value

def confirmed(event):
    if event.get('confirmed') is not True:raise ValueError('Explicit confirmation required')

def listing(stock,event):
    fields(event,'type sku url on evidence confirmed');confirmed(event);identifier(event['sku']);note(event['evidence']);iso(event['on'])
    url,key=canonical_item(event['url'])
    stock.record_listed(event['sku'],key,event['on'],'RECORD_EXISTING_LISTING')
    return dict(sku=event['sku'],listing_id=key,canonical_url=url)

def base(receipt,batch):
    drafts,pricing,names,data,manifest=draft_batch_v75.verify_batch(receipt,batch)
    stock=verify(receipt)
    cat=Catalog(':memory:')
    try:
        draft_batch_v75.populate(cat,stock,json.loads(data['review.json']),pricing,Path(batch).resolve(),names)
        return cat,Stock(cat),digest(encoded(manifest)),stock['receipt']['receipt']['received_on']
    except BaseException:
        cat.close();raise
