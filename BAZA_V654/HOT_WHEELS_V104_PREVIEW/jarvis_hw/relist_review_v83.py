"""Fresh identity/state review and offline draft for a returned or cancelled physical unit."""
import json
from dataclasses import replace,asdict
from .listing_register_v77 import fields,identifier,note,confirmed
from .item_review_v73 import photo
from app.identify import FIELDS
from app.drafts import PACKAGE,CONDITION
from app.stock import cents
from app.search import iso

IDENTITY=tuple(k for k in FIELDS if k not in ('package_condition','car_condition'))

def record(stock,event,used_photos):
    fields(event,'type event_id sku on evidence confirmed observations photos note_de price_eur price_source possession_confirmed')
    confirmed(event); identifier(event['event_id']); sku=identifier(event['sku']);iso(event['on']);note(event['evidence'])
    if event['possession_confirmed'] is not True:raise ValueError('Fresh physical review required')
    db=stock.db
    prior=db.execute('SELECT event_on FROM stock_returns WHERE new_sku=?',(sku,)).fetchone()
    if not prior or event['on']<prior[0] or stock.get(sku)['status']!='stock':raise ValueError('Only a newly returned/cancelled stock unit is eligible')
    car=stock.catalog.get(sku); obs=event['observations'];fields(obs,' '.join(FIELDS))
    if any(obs[k]!=getattr(car,k) for k in IDENTITY):raise ValueError('Identity mismatch; resolve outside this workflow')
    if obs['package_condition'] not in PACKAGE or obs['car_condition'] not in CONDITION:raise ValueError('Explicit supported condition required')
    note(event['note_de']);note(event['price_source'])
    if cents(event['price_eur'])<=0:raise ValueError('Positive manually chosen asking price required')
    photos=event['photos']
    if not isinstance(photos,list) or not 1<=len(photos)<=8:raise ValueError('One to eight fresh photos required')
    hashes=[];paths=[]
    for p in photos:
        fields(p,'path sha256');e=photo(p['path'])
        if e['sha256']!=p['sha256'] or e['sha256'] in used_photos or e['sha256'] in hashes:raise ValueError('Changed or previously used photo')
        hashes.append(e['sha256']);paths.append(e['path'])
    updated=replace(car,photos=tuple(paths),confidence='confirmed',source=event['evidence'],package_condition=obs['package_condition'],car_condition=obs['car_condition'])
    with db:
        db.execute('UPDATE cars SET payload=? WHERE sku=?',(json.dumps(asdict(updated),ensure_ascii=False),sku))
    draft=stock.draft(sku,event['price_eur'],'Manual asking price: '+event['price_source'],event['note_de'],True)
    if [p['sha256'] for p in draft['photos']]!=hashes:raise ValueError('Photo changed during draft')
    used_photos.update(hashes)
    return dict(sku=sku,on=event['on'],draft=draft,photo_sha256=hashes,source_verified=False)
