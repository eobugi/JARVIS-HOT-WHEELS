"""Offline Fandom catalog bridge. No HTTP, no approval inferred from a page name."""
import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit, parse_qs
import zipfile
from PIL import Image, ImageOps

MAX_IMAGE = 12_000_000
MAX_PIXELS = 24_000_000
SCOPES = {'eligible', 'review_unknown_scale', 'review_mixed_scale', 'excluded_type', 'excluded_scale'}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+', unicodedata.normalize('NFKD', s).casefold()))


def read_csv(path, member):
    with zipfile.ZipFile(path) as z:
        if z.getinfo(member).file_size > 10_000_000:
            raise ValueError('Catalog limit')
        return list(csv.DictReader(io.StringIO(z.read(member).decode('utf-8-sig'))))


def build(v25, v26, suggestions=()):
    """Keep page identities rather than merging equal casting names."""
    source = read_csv(v25, 'source_index.csv')
    scope = read_csv(v26, 'scope_index.csv')
    by_url = {r['source']: r for r in scope}
    if len(by_url) != len(scope) or len({r['source'] for r in source}) != len(source):
        raise ValueError('Repeated page identity')
    if set(by_url) != {r['source'] for r in source}:
        raise ValueError('Source/scope mismatch')
    requested = {norm(n) for n in suggestions if norm(n)}
    rows = []
    for r in source:
        s = by_url[r['source']]
        if any(s[k] != r[k] for k in ('name','title','revision')):
            raise ValueError('Catalog identity mismatch')
        u = urlsplit(r['source'])
        if (u.scheme, u.netloc) != ('https','hotwheels.fandom.com') or not u.path.startswith('/wiki/') or parse_qs(u.query) != {'oldid':[r['revision']]} or not r['revision'].isdigit():
            raise ValueError('Unexpected source')
        if s['status'] not in SCOPES:
            raise ValueError('Unknown scope')
        rows.append(dict(r, page_id=digest(r['source'].encode()), scope=s['status'],
                         scope_reason=s['reason'], priority=norm(r['name']) in requested,
                         image_count=0, identity_confirmed=False, variant_confirmed=False))
    order = {'eligible':0,'review_unknown_scale':1,'review_mixed_scale':2,'excluded_type':3,'excluded_scale':4}
    rows.sort(key=lambda r:(order[r['scope']],not r['priority'],norm(r['name']),r['source']))
    return {'schema':'jarvis-fandom-index-v709','catalog_sha256':{'V25':digest(Path(v25).read_bytes()),'V26':digest(Path(v26).read_bytes())},'rows':rows}


def shortlist(index, name):
    """Exact normalized name, all page collisions retained. Never confirms identity."""
    key=norm(name)
    return [r for r in index['rows'] if key and norm(r['name'])==key]


def image_info(raw):
    if not raw or len(raw)>MAX_IMAGE:
        raise ValueError('Image bytes')
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>MAX_PIXELS or getattr(im,'n_frames',1)!=1:
            raise ValueError('Image format/size')
        im.load()
        im=ImageOps.exif_transpose(im).convert('RGB')
        if min(im.size)<32:
            raise ValueError('Image too small')
        return im.size, digest(str(im.size).encode()+im.tobytes())


def import_images(index, manifest, directory):
    """Local files only. A recorded permission is a claim requiring review, not a legal verification."""
    directory=Path(directory).resolve(strict=True)
    pages={r['page_id']:r for r in index['rows']}
    rows=[]; seen=set(); seen_pixels=set()
    for item in manifest:
        page=pages[item['page_id']]
        if page['scope'].startswith('excluded'):
            raise ValueError('Out of scope')
        filename=item['file']
        if not isinstance(filename,str) or Path(filename).name!=filename or filename in ('','.','..'):
            raise ValueError('Local basename required')
        p=directory/filename
        if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_IMAGE:
            raise ValueError('Invalid local image')
        required=('image_source','author','rights_basis','rights_evidence')
        if any(not isinstance(item.get(k),str) or not item[k].strip() for k in required):
            raise ValueError('Provenance and rights evidence required')
        raw=p.read_bytes(); h=digest(raw); size,pixels=image_info(raw)
        if h in seen or pixels in seen_pixels:
            raise ValueError('Duplicate reference pixels or bytes')
        seen.add(h); seen_pixels.add(pixels)
        rows.append({'page_id':page['page_id'],'name':page['name'],'page_source':page['source'],
                     'scope':page['scope'],'file':filename,'sha256':h,'pixel_sha256':pixels,
                     'width':size[0],'height':size[1],**{k:item[k] for k in required},
                     'parent_sha256':h,'model_reviewed':False,'variant_reviewed':False,
                     'rights_reviewed':False,'variant':None})
    return {'schema':'jarvis-fandom-local-references-v709','catalog_sha256':index['catalog_sha256'],'rows':rows}


def provisional_bank(registry, directory, page_ids, exclude=()):
    """V454 compatibility. No automatic review, no variant label. Bound existing V495/V520 limits."""
    directory=Path(directory).resolve(strict=True); wanted=set(page_ids); excluded=set(exclude)
    out=[]; size=0; pixels=0
    for r in registry['rows']:
        if r['page_id'] not in wanted or excluded.intersection((r['sha256'],r['parent_sha256'],r['pixel_sha256'])):
            continue
        # Rights review must be explicit, tied to this exact record by local operator.
        if r.get('scope') != 'eligible' or r.get('rights_reviewed') is not True or r.get('model_reviewed') is not True:
            continue
        filename=r['file']
        if Path(filename).name!=filename: raise ValueError('Local basename required')
        path=directory/filename
        if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_IMAGE:raise ValueError('Invalid local image')
        raw=path.read_bytes(); dim,ph=image_info(raw)
        if digest(raw)!=r['sha256'] or ph!=r['pixel_sha256']:raise ValueError('Image changed')
        size+=len(raw);pixels+=dim[0]*dim[1]
        if len(out)>=64 or size>80_000_000 or pixels>48_000_000:raise ValueError('Reference selection exceeds V495/V520 budget')
        out.append(dict(variant=r['name'],source=r['image_source'],sha256=r['sha256'],parent_sha256=r['parent_sha256'],image=base64.b64encode(raw).decode('ascii'),reviewed=False))
    return out


def review(registry, decisions):
    """Separate explicit operator decisions by exact image hash and page ID. Never approve a variant."""
    by_key={(r['sha256'],r['page_id']):r for r in registry['rows']}
    seen=set()
    for d in decisions:
        key=(d['sha256'],d['page_id'])
        if key in seen or key not in by_key:raise ValueError('Invalid or repeated decision')
        seen.add(key)
        if any(type(d.get(k)) is not bool for k in ('rights_reviewed','model_reviewed')) or not isinstance(d.get('reviewer'),str) or not d['reviewer'].strip() or not isinstance(d.get('review_note'),str) or not d['review_note'].strip():raise ValueError('Explicit review required')
    output=json.loads(json.dumps(registry))
    lookup={(r['sha256'],r['page_id']):r for r in output['rows']}
    for d in decisions:
        lookup[(d['sha256'],d['page_id'])].update({k:d[k] for k in ('rights_reviewed','model_reviewed','reviewer','review_note')})
    return output


def write_new(path,value):
    with Path(path).open('x',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    b=sub.add_parser('index');b.add_argument('v25');b.add_argument('v26');b.add_argument('out');b.add_argument('--priority',action='append',default=[])
    i=sub.add_parser('import');i.add_argument('index');i.add_argument('manifest');i.add_argument('directory');i.add_argument('out')
    r=sub.add_parser('review');r.add_argument('registry');r.add_argument('decisions');r.add_argument('out')
    e=sub.add_parser('export');e.add_argument('registry');e.add_argument('directory');e.add_argument('out');e.add_argument('--page-id',action='append',required=True);e.add_argument('--exclude',action='append',default=[])
    a=p.parse_args(); load=lambda p:json.loads(Path(p).read_text(encoding='utf-8'))
    if a.cmd=='index':v=build(a.v25,a.v26,a.priority)
    elif a.cmd=='import':v=import_images(load(a.index),load(a.manifest),a.directory)
    elif a.cmd=='review':v=review(load(a.registry),load(a.decisions))
    else:v=provisional_bank(load(a.registry),a.directory,a.page_id,a.exclude)
    write_new(a.out,v)
    print('Records:',len(v['rows']) if isinstance(v,dict) else len(v))

if __name__=='__main__':main()
