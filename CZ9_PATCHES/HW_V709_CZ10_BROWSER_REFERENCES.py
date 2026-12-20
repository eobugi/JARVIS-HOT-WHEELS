"""Offline intake of a browser's saved complete HTML page; candidates only."""
import argparse, base64, hashlib, html, io, json, os, re, sys, types, unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
from PIL import Image, ImageOps

HEAD='a1331e575a8296774c30cfc2e8c69655aa7606a8'
FIRST_SHA='d261726a1235bafbd73e95ef8dadcf3c721f21e1f86ab3b305da5ea5ecfedd23'
INDEX_SHA='70654062cc30e4301a0fdcc54a6707daaa1bc5157b8b253f9efd0e86f23cfe1e'
MAX_PAGE=10_000_000
MAX_IMAGE=12_000_000
MAX_TOTAL=80_000_000
MAX_IMAGES=80
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().replace('_',' ').split())
def wiki_title(s):
    u=urlsplit(s)
    if u.scheme or u.netloc:
        if u.scheme!='https' or u.netloc!='hotwheels.fandom.com': return ''
    if not u.path.startswith('/wiki/'): return ''
    return unquote(u.path[6:]).replace('_',' ')
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[];self.images=[];self.row=None;self.count=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='tr':
            if self.row is not None: self.rows.append(self.row)
            self.row={'hints':[],'images':[]}
        elif tag=='a' and self.row is not None:
            v=wiki_title(a.get('href') or '')
            if v: self.row['hints'].append(v[:250])
            if a.get('title'): self.row['hints'].append(a['title'][:250])
        elif tag=='img':
            item={'src':a.get('src') or '', 'hints':[(a.get(k) or '')[:250] for k in ('alt','title')]}
            if self.row is not None: self.row['images'].append(item)
            else: self.images.append(item)
            self.count+=1
            need(self.count<=5000,'Too many image elements')
    def handle_endtag(self,tag):
        if tag=='tr' and self.row is not None:
            self.rows.append(self.row);self.row=None
    def records(self):
        for r in self.rows+([self.row] if self.row else []):
            for i in r['images']:
                yield i,r['hints']
        for i in self.images: yield i,[]
def index_map(raw):
    need(sha(raw)==INDEX_SHA,'Catalog SHA mismatch')
    d=json.loads(raw);need(d['schema']=='jarvis-fandom-index-v709','Catalog schema')
    out={}
    for r in d['rows']:
        need(sha(r['source'].encode())==r['page_id'],'Catalog identity mismatch')
        if r['scope']=='eligible':
            for key in {norm(r['name']),norm(r['title'])}:
                out.setdefault(key,{})[r['page_id']]={k:r[k] for k in ('name','page_id','source')}
    return out
def local_asset(page,assets,src):
    u=urlsplit(src)
    if u.scheme or u.netloc or u.query or not u.path: return None
    s=unquote(u.path)
    if '\\' in s or '\x00' in s: return None
    rel=Path(s)
    if rel.is_absolute() or '..' in rel.parts: return None
    p=page.parent/rel
    if assets not in p.parents: return None
    if p.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'): return None
    return p
def inspect_image(raw):
    with Image.open(io.BytesIO(raw)) as im:
        need(im.format in ('JPEG','PNG','WEBP') and getattr(im,'n_frames',1)==1,'Format')
        need(min(im.size)>=32 and im.width*im.height<=24_000_000,'Image dimensions')
        ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[im.format]
        im=ImageOps.exif_transpose(im).convert('RGB')
        pixel=sha(str(im.size).encode()+b'\0'+im.tobytes())
        return ext,im.size,pixel
def write_new(p,raw):
    with p.open('xb') as f:f.write(raw)
def collect(page,assets,source_url,index,target,read):
    u=urlsplit(source_url)
    need(u.scheme=='https' and u.netloc=='hotwheels.fandom.com' and u.path.startswith('/wiki/') and not u.fragment,'Explicit Fandom page URL required')
    need(assets.parent==page.parent and assets.is_dir() and not assets.is_symlink(),'Select local companion files directory')
    raw=read(page,MAX_PAGE);lookup=index_map(read(index,10_000_000))
    parser=Page();parser.feed(raw.decode('utf-8-sig',errors='strict'));parser.close()
    candidates=[];seen={};pixels={};skipped={};total=0
    def skip(k): skipped[k]=skipped.get(k,0)+1
    for item,row_hints in parser.records():
        p=local_asset(page,assets,item['src'])
        if p is None:skip('not_local_image');continue
        try: photo=read(p,MAX_IMAGE);ext,size,pixel=inspect_image(photo)
        except (OSError,ValueError,Image.DecompressionBombError):skip('unreadable_or_bad_image');continue
        h=sha(photo)
        # Exact label or table-row links only; title collisions kept, not chosen.
        names={}
        for hint in item['hints']+row_hints:
            names.update(lookup.get(norm(hint),{}))
        if h in seen or pixel in pixels:
            existing=seen.get(h) or pixels[pixel]
            names.update({x['page_id']:x for x in existing['models']})
            existing['models']=sorted(names.values(),key=lambda x:x['page_id'])
            existing['hints']=list(dict.fromkeys(existing['hints']+item['hints']+row_hints))[:30]
            skip('duplicates');continue
        if len(candidates)>=MAX_IMAGES or total+len(photo)>MAX_TOTAL:
            skip('batch_limit');continue
        total+=len(photo)
        filename=h+ext
        write_new(target/filename,photo)
        candidates.append(dict(file=filename,sha256=h,pixel_sha256=pixel,size=list(size),source_page=source_url,
            source_local_asset=str(p.relative_to(page.parent)),hints=list(dict.fromkeys((item['hints']+row_hints)))[:30],
            models=sorted(names.values(),key=lambda x:x['page_id']),rights_reviewed=False,model_reviewed=False,variant_reviewed=False))
        seen[h]=pixels[pixel]=candidates[-1]
    result=dict(status='browser_reference_candidates_prepared',page_sha256=sha(raw),source_page=source_url,source_url_operator_claim=True,index_sha256=INDEX_SHA,
        candidates=candidates,skipped=skipped,bytes=total,approved=0,field_accuracy_measured=False)
    write_new(target/'candidates.json',json.dumps(result,ensure_ascii=False,indent=2).encode())
    esc=lambda s:html.escape(str(s),quote=True)
    cards=[]
    for r in candidates:
        names=' | '.join(x['name'] for x in r['models']) or 'Brak dokładnego dopasowania nazwy'
        cards.append('<section><img loading="lazy" src="'+esc(r['file'])+'"><p>'+esc(names)+'</p><small>'+esc(r['source_local_asset'])+'</small></section>')
    panel='<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\'; style-src \'unsafe-inline\'"><title>Referencje do przeglądu</title><style>body{font:16px system-ui;margin:24px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}section{border:1px solid #bbb;padding:10px;overflow-wrap:anywhere}img{width:100%;height:160px;object-fit:contain}</style><h1>Kandydaci referencyjni</h1><p>Źródło: '+esc(source_url)+'. Brak zatwierdzonych praw i modeli. Nie używać jako gotowego banku.</p><main>'+''.join(cards)+'</main>'
    write_new(target/'review.html',panel.encode())
    return result
def load_first(path):
    raw=path.read_bytes();need(sha(raw)==FIRST_SHA,'FIRST_SCAN adapter SHA mismatch')
    m=types.ModuleType('_first');m.__file__=str(path);exec(compile(raw,str(path),'exec'),m.__dict__);return m
def child(page,assets,url,index,target,first):
    f=load_first(first)
    r=collect(page,assets,url,index,target,f.read_regular)
    print(json.dumps(dict(status=r['status'],images=len(r['candidates']),exact_name_candidates=sum(bool(x['models']) for x in r['candidates']),approved=0,skipped=r['skipped']),indent=2),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for a in ('expected-head','page','assets','url'):p.add_argument('--'+a,required=True)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'Use -I -B')
    patches=Path.home()/'Downloads/JARVIS HOT WHEELS/REPO_HOT_WHEELS_PARTIAL/CZ9_PATCHES'
    first=patches/'HW_V709_CZ10_GUARDED_FIRST_SCAN.py';f=load_first(first)
    g=f.load(Path('/Volumes/Extreme SSD/JOANNA/ARCHIWA WSPÓLNE/NARZEDZIA/JOANNA_GUARD.py'),f.GUARD_SHA).Guard()
    b=f.load(patches/'HW_V709_CZ10_GUARDED_PREFLIGHT.py',f.BASE_SHA)
    head=a.expected_head;g.code_path(Path(__file__),'hot-wheels',head)
    need(Path(__file__)==patches/Path(__file__).name,'Run committed module from repo')
    before,_=b.inspect(g,head,anchor=HEAD);b.require_venv(g)
    _,root,pilot,_=b.gates(g,head,anchor=HEAD)
    need(Path(sys.prefix)==root/'DEPENDENCIES_CZ10_V709/venv','Accepted SSD venv required')
    page=g.source(Path(a.page),'hot-wheels');assets=Path(a.assets)
    need(assets.is_absolute() and assets.parent==page.parent and not any(q.is_symlink() for q in (assets,*assets.parents)),'Unsafe companion path')
    index=g.source(pilot/'catalog_index.json','hot-wheels')
    old=sha(f.read_regular(page,MAX_PAGE))
    target,identity=b.make_scratch(g,head,anchor=HEAD);print('SSD scratch:',target,flush=True)
    raw=f.read_regular(Path(__file__),1_000_000)
    invoke="import sys,base64,hashlib;from pathlib import Path;r=base64.b64decode(sys.argv[1]);assert hashlib.sha256(r).hexdigest()==sys.argv[2];d={'__name__':'_browser_child'};exec(compile(r,'browser_child','exec'),d);d['child'](Path(sys.argv[3]),Path(sys.argv[4]),sys.argv[5],*map(Path,sys.argv[6:9]))"
    try:
        need(b.sandbox_run(g,target,identity,['-c',b.SMOKE,str(target),str(pilot/'ASSEMBLY_PASS.txt')],30)==0,'Sandbox failed')
        rc=b.sandbox_run(g,target,identity,['-c',invoke,base64.b64encode(raw).decode(),sha(raw),str(page),str(assets),a.url,str(index),str(target),str(first)],300)
    finally:
        after,_=b.inspect(g,head,anchor=HEAD);need(before==after,'Pilot/Git changed')
        need(sha(f.read_regular(page,MAX_PAGE))==old,'Saved page changed')
    need(rc==0,'Offline candidate import failed; scratch preserved')
    report=f.read_regular(target/'candidates.json',10_000_000);r=json.loads(report)
    need(r['page_sha256']==old and r['approved']==0 and r['status']=='browser_reference_candidates_prepared','Report mismatch')
    for row in r['candidates']:
        need(re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',row['file']) is not None,'File name')
        need(sha(f.read_regular(target/row['file'],MAX_IMAGE))==row['sha256'],'Image readback')
        need(not any(row[k] for k in ('rights_reviewed','model_reviewed','variant_reviewed')),'Approval flag')
    result=dict(status='guarded_browser_reference_candidates_prepared',head=head,images=len(r['candidates']),approved=0,report_sha256=sha(report),panel=str(target/'review.html'),panel_sha256=sha(f.read_regular(target/'review.html',10_000_000)),pilot_unchanged=True,production_modified=False,field_accuracy_measured=False)
    data=json.dumps(result,indent=2).encode();b.live(g,target,identity);g.write(g.destination(target/'BROWSER_REFERENCE_RECEIPT.json','hot-wheels','data',head),[data],sha(data))
    print(data.decode(),flush=True)
if __name__=='__main__':main()
