"""Bounded acquisition batches and review-only visual shortlist. Never auto-approve labels."""
import argparse
import html
import io
import json
from pathlib import Path
import time
from PIL import Image, ImageOps
from . import fandom_acquire_v709 as acq
from . import fandom_bank_v709 as bank


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def batches(index):
    rows=sorted(acq.queue(index),key=lambda r:(not r['priority'],bank.norm(r['name']),r['page_id']))
    ids=[r['page_id'] for r in rows]
    if len(set(ids))!=len(ids): raise ValueError('Repeated page ID')
    return [ids[i:i+acq.MAX_BATCH] for i in range(0,len(ids),acq.MAX_BATCH)]


def run_batch(index, root, number, contact, transport=acq.fetch, delay=1.0):
    """One bounded batch per invocation; completed/partial attempts preserved separately."""
    groups=batches(index)
    if not 1<=number<=len(groups): raise ValueError('Invalid batch number')
    if not isinstance(contact,str) or not contact.strip() or any(c in contact for c in '\r\n'):
        raise ValueError('Contact required')
    root=Path(root);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if root.is_symlink(): raise ValueError('Symlink root')
    base=root/f'batch_{number:04d}';base.mkdir(mode=0o700,exist_ok=True)
    if base.is_symlink(): raise ValueError('Symlink batch')
    attempt=1
    while True:
        out=base/f'attempt_{attempt:04d}'
        try: out.mkdir(mode=0o700);break
        except FileExistsError: attempt+=1
    def paced(url,limit,who):
        if delay: time.sleep(max(1,delay))
        return transport(url,limit,who)
    discovery=acq.discover(index,groups[number-1],contact,paced)
    bank.write_new(out/'discovery.json',discovery)
    plan=discovery['plan']; reports=[]
    for i in range(0,len(plan),acq.MAX_BATCH):
        folder=out/f'images_{i//acq.MAX_BATCH+1:03d}'
        report=acq.acquire(index,plan[i:i+acq.MAX_BATCH],folder,contact,paced)
        reports.append(str(folder.relative_to(root)/'acquisition.json'))
    result={'schema':'jarvis-fandom-batch-v709','catalog_sha256':index['catalog_sha256'],
            'number':number,'attempt':attempt,'page_ids':groups[number-1],
            'discovery_errors':discovery['errors'],'candidate_titles':len(plan),'reports':reports,
            'state':'attempt_complete','reviewed':False}
    bank.write_new(out/'batch.json',result)
    return out,result


def collect(index,root):
    """Read immutable attempt reports; recheck every candidate's actual bytes before counting."""
    root=Path(root).resolve(strict=True); known={r['page_id'] for r in acq.queue(index)}
    groups=batches(index);rows=[]; problems=[]; attempted=set(); seen={}; pixels={}
    for report in sorted(root.glob('batch_*/attempt_*/batch.json')):
        try:
            if not report.resolve().is_relative_to(root): raise ValueError('Path escape')
            b=load(report);n=b['number']
            if b['catalog_sha256']!=index['catalog_sha256'] or not 1<=n<=len(groups) or b['page_ids']!=groups[n-1]: raise ValueError('Batch identity')
            attempted.add(n)
            for rel in b['reports']:
                p=(root/rel).resolve(strict=True)
                if not p.is_relative_to(report.parent.resolve()) or p.name!='acquisition.json': raise ValueError('Report path')
                a=load(p)
                if a['catalog_sha256']!=index['catalog_sha256']: raise ValueError('Catalog changed')
                for r in a['rows']:
                    if r['state']!='pending_review': continue
                    if not r['candidate_page_ids'] or not set(r['candidate_page_ids'])<=known: raise ValueError('Scope')
                    if Path(r['file']).name!=r['file']: raise ValueError('Image basename')
                    f=p.parent/r['file']
                    if f.is_symlink() or f.stat().st_size>bank.MAX_IMAGE: raise ValueError('Image path/size')
                    raw=f.read_bytes();dim,ph=bank.image_info(raw);h=bank.digest(raw)
                    if (h,ph)!=(r['sha256'],r['pixel_sha256']): raise ValueError('Image changed')
                    if h in seen or ph in pixels:
                        prior=seen.get(h,pixels.get(ph));prior['candidate_page_ids']=sorted(set(prior['candidate_page_ids'])|set(r['candidate_page_ids']))
                        prior['duplicate_sources'].append(str(p.relative_to(root)));continue
                    row=dict(r,file=str(f.relative_to(root)),model_reviewed=False,rights_reviewed=False,variant_reviewed=False,duplicate_sources=[])
                    seen[h]=row;pixels[ph]=row;rows.append(row)
        except Exception as e: problems.append({'report':str(report.relative_to(root)),'error':str(e)[:300]})
    return {'schema':'jarvis-fandom-inventory-v709','catalog_sha256':index['catalog_sha256'],'attempted_batches':sorted(attempted),'total_batches':len(groups),'rows':rows,'problems':problems,'confirmed_models':0}


def review_html(index, inventory, root):
    if inventory['catalog_sha256']!=index['catalog_sha256']: raise ValueError('Catalog changed')
    names={r['page_id']:r['name'] for r in index['rows']};root=Path(root).resolve()
    esc=lambda s:html.escape(str(s),quote=True)
    from urllib.parse import quote
    parts=['<!doctype html><meta charset="utf-8"><title>JARVIS: kandydaci do weryfikacji</title><style>body{font:16px system-ui;max-width:950px;margin:2em auto}article{border-bottom:1px solid #bbb;padding:1em}img{max-width:320px;max-height:240px}</style><h1>Kandydaci do ręcznej weryfikacji</h1><p>Żaden model ani wariant nie został automatycznie zatwierdzony.</p>']
    for r in inventory['rows']:
        p=(root/r['file']).resolve(strict=True)
        if not p.is_relative_to(root): raise ValueError('Image path')
        parts.append('<article><img src="'+esc(quote(r['file']))+'" loading="lazy"><p>'+esc(', '.join(names[i] for i in r['candidate_page_ids']))+'</p><p>'+esc(r['image_source'])+'</p><p>'+esc(r['author'])+' | '+esc(r['rights_basis'])+'</p><small>'+esc(r['sha256'])+'</small></article>')
    return '\n'.join(parts)



def review_import(index, root, decisions, out):
    """Rebuild inventory, then copy only explicitly approved exact bytes into a new bank."""
    if not 1<=len(decisions)<=64: raise ValueError('Review batch must contain 1..64 decisions')
    inv=collect(index,root)
    if inv['problems']: raise ValueError('Inventory contains integrity problems')
    rows={r['sha256']:r for r in inv['rows']};root=Path(root).resolve(strict=True)
    selected=[];manifest=[];seen=set();total=0
    for d in decisions:
        h=d['sha256'];r=rows[h];pid=d['page_id']
        if h in seen or pid not in r['candidate_page_ids'] or d.get('model_reviewed') is not True or d.get('rights_reviewed') is not True:
            raise ValueError('Explicit review of exact candidate required')
        if any(not isinstance(d.get(k),str) or not d[k].strip() for k in ('reviewer','review_note')): raise ValueError('Review evidence required')
        f=(root/r['file']).resolve(strict=True)
        if not f.is_relative_to(root) or f.stat().st_size>bank.MAX_IMAGE: raise ValueError('Image path/size')
        raw=f.read_bytes();_,ph=bank.image_info(raw)
        if (bank.digest(raw),ph)!=(h,r['pixel_sha256']): raise ValueError('Image changed')
        total+=len(raw)
        if total>80_000_000: raise ValueError('Import byte limit')
        name=f.name;selected.append((name,raw));seen.add(h)
        manifest.append(dict(page_id=pid,file=name,**{k:r[k] for k in ('image_source','author','rights_basis','rights_evidence')}))
    out=Path(out);out.mkdir(mode=0o700,parents=False,exist_ok=False)
    for name,raw in selected:
        with (out/name).open('xb') as f:f.write(raw)
    reg=bank.review(bank.import_images(index,manifest,out),decisions)
    bank.write_new(out/'registry.json',reg)
    bank.write_new(out/'decisions.json',decisions)
    return reg


def descriptor(raw):
    """Coarse spatial color descriptor, experimental; not invariant to viewpoint/background."""
    bank.image_info(raw)
    with Image.open(io.BytesIO(raw)) as im:
        im=ImageOps.exif_transpose(im).convert('RGB').resize((8,8),Image.Resampling.BOX)
        return tuple(v/255 for v in im.tobytes())


def shortlist(raw, registry, directory, exclude=(), top=5):
    """Only explicitly reviewed references, never candidates or variants. Return hints only."""
    if not 1<=top<=20: raise ValueError('Invalid top')
    if len(registry['rows'])>1000: raise ValueError('Pilot reference limit')
    q=descriptor(raw);_,ph=bank.image_info(raw);excluded=set(exclude)|{bank.digest(raw),ph}
    root=Path(directory).resolve(strict=True);best={}
    for r in registry['rows']:
        if r.get('scope')!='eligible' or r.get('rights_reviewed') is not True or r.get('model_reviewed') is not True: continue
        if excluded.intersection((r['sha256'],r['pixel_sha256'],r['parent_sha256'])): continue
        if Path(r['file']).name!=r['file']: raise ValueError('Image basename')
        f=root/r['file']
        if f.is_symlink() or f.stat().st_size>bank.MAX_IMAGE: raise ValueError('Image path/size')
        b=f.read_bytes();_,p=bank.image_info(b)
        if bank.digest(b)!=r['sha256'] or p!=r['pixel_sha256']: raise ValueError('Image changed')
        d=descriptor(b);distance=sum(abs(a-b) for a,b in zip(q,d))/len(q)
        hint={'page_id':r['page_id'],'name':r['name'],'reference_sha256':r['sha256'],'distance':distance,'confirmed':False}
        if r['page_id'] not in best or distance<best[r['page_id']]['distance']:best[r['page_id']]=hint
    return {'method':'experimental_spatial_color_8x8','suggestions':sorted(best.values(),key=lambda x:(x['distance'],x['page_id']))[:top], 'model_confirmed':False,'variant_confirmed':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('run');a.add_argument('index');a.add_argument('root');a.add_argument('--batch',type=int,required=True);a.add_argument('--contact',required=True)
    a=s.add_parser('inventory');a.add_argument('index');a.add_argument('root');a.add_argument('out');a.add_argument('--html',action='store_true')
    a=s.add_parser('plan');a.add_argument('index');a.add_argument('out')
    a=s.add_parser('review-import');a.add_argument('index');a.add_argument('root');a.add_argument('decisions');a.add_argument('out')
    a=s.add_parser('shortlist');a.add_argument('index');a.add_argument('registry');a.add_argument('image');a.add_argument('out');a.add_argument('--exclude',action='append',default=[])
    args=p.parse_args();idx=load(args.index)
    if args.cmd=='run':
        out,result=run_batch(idx,args.root,args.batch,args.contact);print(out,result)
    elif args.cmd=='plan':bank.write_new(args.out,batches(idx))
    elif args.cmd=='review-import':
        result=review_import(idx,args.root,load(args.decisions),args.out);print('Reviewed references:',len(result['rows']))
    elif args.cmd=='shortlist':
        reg=load(args.registry)
        if reg['catalog_sha256']!=idx['catalog_sha256']:raise ValueError('Catalog changed')
        f=Path(args.image)
        if f.stat().st_size>bank.MAX_IMAGE:raise ValueError('Image byte limit')
        bank.write_new(args.out,shortlist(f.read_bytes(),reg,Path(args.registry).parent,args.exclude))
    else:
        result=collect(idx,args.root);bank.write_new(args.out,result)
        if args.html:
            with (Path(args.root)/('review_'+Path(args.out).stem+'.html')).open('x',encoding='utf-8') as f:f.write(review_html(idx,result,args.root))
        print('Candidates:',len(result['rows']),'Problems:',len(result['problems']))

if __name__=='__main__':main()
