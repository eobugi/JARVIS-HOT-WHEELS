"""Bounded Commons acquisition for the Fandom index. No Fandom scraping or automatic identity approval."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from . import fandom_bank_v709 as bank

API = 'https://commons.wikimedia.org/w/api.php'
LICENSES = {'https://creativecommons.org/licenses/by/4.0/',
            'https://creativecommons.org/licenses/by-sa/4.0/',
            'https://creativecommons.org/licenses/by/3.0/',
            'https://creativecommons.org/licenses/by-sa/3.0/',
            'https://creativecommons.org/publicdomain/zero/1.0/'}
MAX_BATCH = 10
SEEDS = {
    'File:HOTWHEELS CHEVROLET COPO CAMARO.jpg': ("'13 COPO Camaro", "'18 COPO Camaro SS", "'68 COPO Camaro", "'69 COPO Camaro"),
    'File:HOT WHEELS MAINLINE 2013 - CHEVY CAMARO.jpg': ('2013 Hot Wheels Chevy Camaro Special Edition',),
    'File:HW GR SUPRA.jpg': ("'20 Toyota GR Supra", '2021 Toyota GR Supra'),
}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, limit, contact):
    u = urlsplit(url)
    if u.scheme != 'https' or u.netloc not in ('commons.wikimedia.org', 'upload.wikimedia.org') or u.fragment:
        raise ValueError('Unapproved endpoint')
    if u.netloc == 'commons.wikimedia.org' and u.path != '/w/api.php':
        raise ValueError('Unapproved API path')
    if u.netloc == 'upload.wikimedia.org' and not u.path.startswith('/wikipedia/commons/'):
        raise ValueError('Unapproved image path')
    req = Request(url, headers={'User-Agent': 'JarvisHWReference/0.1 ('+contact+')', 'Accept-Encoding': 'identity'})
    with build_opener(NoRedirect()).open(req, timeout=30) as response:
        raw = response.read(limit+1)
    if len(raw)>limit: raise ValueError('Response too large')
    return raw


def queue(index):
    return [{'page_id':r['page_id'], 'name':r['name'], 'page_source':r['source'],
             'search': 'Hot Wheels '+r['name'], 'priority':r['priority']}
            for r in index['rows'] if r['scope']=='eligible']


def seed_plan(index):
    result=[]
    for title, names in SEEDS.items():
        pages=[r['page_id'] for r in index['rows'] if r['scope']=='eligible' and r['name'] in names]
        if pages: result.append({'title':title,'candidate_page_ids':pages})
    return result


def discover(index, page_ids, contact, transport=fetch):
    """Search only a small explicitly selected batch. Titles are leads, not verified labels."""
    if not 1<=len(page_ids)<=MAX_BATCH or len(set(page_ids))!=len(page_ids):
        raise ValueError('Discovery batch must contain 1..10 distinct pages')
    pages={r['page_id']:r for r in index['rows'] if r['scope']=='eligible'}
    if not set(page_ids)<=pages.keys(): raise ValueError('Out of scope')
    found={}; errors=[]
    for pid in page_ids:
        try:
            name=pages[pid]['name'].replace('"',' ')
            q=urlencode({'action':'query','format':'json','list':'search','srnamespace':6,'srlimit':5,
                         'srsearch':'"Hot Wheels" "'+name+'"','maxlag':5})
            data=json.loads(transport(API+'?'+q,2_000_000,contact))
            for hit in data['query']['search'][:5]:
                title=hit['title']
                if title.startswith('File:'):
                    found.setdefault(title,[])
                    if pid not in found[title]: found[title].append(pid)
        except Exception as e: errors.append({'page_id':pid,'error':type(e).__name__+': '+str(e)[:300]})
    return {'plan':[{'title':t,'candidate_page_ids':ids} for t,ids in found.items()], 'errors':errors}


def license_url(s):
    if not isinstance(s,str): return ''
    if s.startswith('http://creativecommons.org/'):
        s='https://'+s[len('http://'):]
    return s.rstrip('/')+'/'


def acquire(index, plan, out, contact, transport=fetch):
    if not isinstance(contact,str) or not contact.strip() or any(c in contact for c in '\r\n'):
        raise ValueError('Contact required for Wikimedia User-Agent')
    if not 1<=len(plan)<=MAX_BATCH: raise ValueError('Batch must contain 1..10 titles')
    pages={r['page_id'] for r in index['rows'] if r['scope']=='eligible'}
    seen=set()
    for task in plan:
        title=task['title']; ids=task['candidate_page_ids']
        if not title.startswith('File:') or title in seen or not ids or not set(ids)<=pages:
            raise ValueError('Invalid acquisition task')
        seen.add(title)
    out=Path(out);out.mkdir(mode=0o700,parents=False,exist_ok=False)
    rows=[]; hashes=set(); pixel_hashes=set()
    for task in plan:
        row=dict(task, state='blocked', model_reviewed=False, rights_reviewed=False, variant_reviewed=False)
        try:
            query=urlencode({'action':'query','format':'json','formatversion':2,'titles':task['title'],
                              'prop':'imageinfo','iiprop':'url|size|mime|extmetadata','iilimit':1,'maxlag':5})
            payload=json.loads(transport(API+'?'+query, 2_000_000, contact))
            page,=payload['query']['pages']; info,=page['imageinfo']
            if page['title'].replace('_',' ')!=task['title'].replace('_',' '): raise ValueError('Unexpected file identity')
            md=info['extmetadata']; value=lambda key:md.get(key,{}).get('value','')
            lic=license_url(value('LicenseUrl')); author=value('Artist')
            if lic not in LICENSES or not isinstance(author,str) or not author.strip():
                raise ValueError('Missing or unsupported license/author')
            if not isinstance(info['size'],int) or not 0<info['size']<=bank.MAX_IMAGE or info['mime'] not in ('image/jpeg','image/png','image/webp'):
                raise ValueError('Image limit or MIME')
            source=info['descriptionurl']; u=urlsplit(source)
            if u.scheme!='https' or u.netloc!='commons.wikimedia.org': raise ValueError('Invalid source')
            raw=transport(info['url'], bank.MAX_IMAGE, contact)
            if len(raw)!=info['size']: raise ValueError('Image size mismatch')
            dims,ph=bank.image_info(raw); h=bank.digest(raw)
            if h in hashes or ph in pixel_hashes: raise ValueError('Duplicate reference')
            from PIL import Image
            from io import BytesIO
            with Image.open(BytesIO(raw)) as im: suffix={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[im.format]
            name=h+suffix
            with (out/name).open('xb') as f: f.write(raw)
            hashes.add(h);pixel_hashes.add(ph)
            row.update(state='pending_review',file=name,sha256=h,pixel_sha256=ph,width=dims[0],height=dims[1],
                       image_source=source,author=author,rights_basis=lic,rights_evidence=source,
                       original_url=info['url'],commons_title=page['title'])
        except Exception as e:
            row['error']=type(e).__name__+': '+str(e)[:300]
        rows.append(row)
    result={'schema':'jarvis-commons-acquire-v709','catalog_sha256':index['catalog_sha256'],'rows':rows}
    bank.write_new(out/'acquisition.json',result)
    return result


def prepare_import(index, acquisition, decisions, directory):
    if acquisition['catalog_sha256']!=index['catalog_sha256']: raise ValueError('Catalog changed')
    rows={r['sha256']:r for r in acquisition['rows'] if r['state']=='pending_review'}
    manifest=[]; review=[]; seen=set()
    for d in decisions:
        h=d['sha256']; r=rows[h]; pid=d['page_id']
        if h in seen or pid not in r['candidate_page_ids']: raise ValueError('Invalid decision')
        if d.get('model_reviewed') is not True or d.get('rights_reviewed') is not True:
            raise ValueError('Both reviews required')
        seen.add(h)
        manifest.append(dict(page_id=pid,**{k:r[k] for k in ('file','image_source','author','rights_basis','rights_evidence')}))
        review.append(d)
    registry=bank.import_images(index,manifest,directory)
    if {r['sha256'] for r in registry['rows']}!=seen: raise ValueError('Image changed')
    return bank.review(registry,review)


def coverage(index, registry):
    if registry['catalog_sha256']!=index['catalog_sha256']: raise ValueError('Catalog changed')
    eligible={r['page_id'] for r in index['rows'] if r['scope']=='eligible'}
    usable={r['page_id'] for r in registry['rows'] if r['page_id'] in eligible and r.get('rights_reviewed') is True and r.get('model_reviewed') is True}
    return dict(eligible_pages=len(eligible),reviewed_pages=len(usable),missing_pages=len(eligible-usable),variant_confirmed=0)


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('queue','seeds'):
        s=sub.add_parser(cmd);s.add_argument('index');s.add_argument('out')
    s=sub.add_parser('discover');s.add_argument('index');s.add_argument('out');s.add_argument('--page-id',action='append',required=True);s.add_argument('--contact',required=True)
    s=sub.add_parser('acquire');s.add_argument('index');s.add_argument('plan');s.add_argument('out');s.add_argument('--contact',required=True)
    s=sub.add_parser('review-import');s.add_argument('index');s.add_argument('acquisition');s.add_argument('decisions');s.add_argument('directory');s.add_argument('out')
    a=p.parse_args(); load=lambda p:json.loads(Path(p).read_text(encoding='utf-8')); idx=load(a.index)
    if a.cmd=='acquire':
        result=acquire(idx,load(a.plan),a.out,a.contact);print([(r['title'],r['state']) for r in result['rows']]);return
    if a.cmd=='discover':
        result=discover(idx,a.page_id,a.contact);bank.write_new(a.out,result);print('Candidates:',len(result['plan']),'errors:',len(result['errors']));return
    if a.cmd=='queue': result=queue(idx)
    elif a.cmd=='seeds':result=seed_plan(idx)
    else:result=prepare_import(idx,load(a.acquisition),load(a.decisions),a.directory)
    bank.write_new(a.out,result)
    print('Records:',len(result if isinstance(result,list) else result['rows']))

if __name__=='__main__':main()
