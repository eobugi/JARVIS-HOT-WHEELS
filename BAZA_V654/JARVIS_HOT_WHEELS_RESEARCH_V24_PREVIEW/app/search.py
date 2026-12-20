"""EBAY03: link builder and local manual intake, no networking or scraping."""
from urllib.parse import urlencode,urlsplit
from dataclasses import dataclass,asdict
import json
from datetime import date
from .profit import money,count
QUERIES=('Hot Wheels Sammlung','Hot Wheels Sammlungsauflösung','Hot Wheels Konvolut','Hot Wheels Sammlung OVP','Hot Wheels Nachlass','Hot Wheels Paket')
def ebay_url(query,sold=False,max_price=None,*,domestic=True):
    if not isinstance(query,str) or not query.strip(): raise ValueError('Wpisz zapytanie')
    params={'_nkw':query.strip(),'_sop':'12' if sold else '10'}
    if domestic:params['LH_PrefLoc']='1'
    if sold: params.update(LH_Sold='1',LH_Complete='1')
    if max_price is not None: params['_udhi']=str(money(max_price))
    return 'https://www.ebay.de/sch/i.html?'+urlencode(params)
def collection_links(max_price=None): return {q:ebay_url(q,max_price=max_price) for q in QUERIES}

def valid_source(url):
    p=urlsplit(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443) or p.hostname not in ('www.ebay.de','ebay.de'): raise ValueError('Wymagane źródło HTTPS eBay')
    return url

def listing_key(url):
    import re
    p=urlsplit(valid_source(url))
    if p.path.startswith('/itm/'):
        candidate=p.path.rstrip('/').split('/')[-1]
        if re.fullmatch(r'[0-9]+|TEST[A-Za-z0-9]*',candidate): return candidate
    return None

def iso(v):
    d=date.fromisoformat(v)
    if d.isoformat()!=v: raise ValueError('Data ISO YYYY-MM-DD')
    return d

@dataclass(frozen=True)
class Lot:
    lot_id: str
    title: str
    url: str
    observed_on: str
    purchase: str
    inbound: str
    quantity: int
    items: dict
    def __post_init__(self):
        if not self.lot_id.strip() or not self.title.strip(): raise ValueError('Id i tytuł')
        valid_source(self.url); iso(self.observed_on); count(self.quantity)
        money(self.purchase); money(self.inbound)
        if not isinstance(self.items,dict) or any(not isinstance(k,str) or not k.strip() for k in self.items): raise ValueError('SKU')
        if sum(count(v) for v in self.items.values())>self.quantity: raise ValueError('Za dużo przypisanych sztuk')
    @classmethod
    def from_file(cls,path):
        from pathlib import Path
        return cls(**json.loads(Path(path).read_text(encoding='utf-8-sig')))
