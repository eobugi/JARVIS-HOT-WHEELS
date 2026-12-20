"""Visual review, separate from OCR and business records."""
import argparse,base64,html,io,json
from pathlib import Path
from hashlib import sha256
from PIL import ImageDraw
from app.group_photo import open_photo
from preview_v23.regions import propose
from preview_v23.visual import load,compare,crop
from preview_v23.catalog_import import write
from preview_v22.workflow import read_saved
from verify_release import verify
ROOT=Path(__file__).resolve().parents[1]

def report(blob,old=None,refs=(),query_box=None):
    im=open_photo(blob);cues=propose(im);labels=[]
    for r in (old or {}).get('labels',[]):
        l,t,a,b=r['box'];box=[max(0,l-.06),max(0,t-.11),min(1,a+.06),min(1,b+.02)]
        matches=[]
        if refs:
            try:matches=compare(crop(im,box),refs)
            except ValueError:pass
        labels.append(dict(id=r['id'],box=box,ocr_name=r['name'],visual_neighbors=matches,confirmed=False))
    if query_box is not None:
        if not refs:raise ValueError('Selected region needs references')
        matches=compare(crop(im,query_box),refs)
        labels.append(dict(id='MANUAL-QUERY',box=query_box,ocr_name='',visual_neighbors=matches,confirmed=False))
    return dict(schema='jarvis-visual-review-v23',source_sha256=sha256(blob).hexdigest(),blue_edge_cues=cues,label_contexts=labels,physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False,visual_accuracy_verified=False)

def page(blob,r):
    im=open_photo(blob);im.thumbnail((1500,1500));d=ImageDraw.Draw(im)
    for group,color in [(r['blue_edge_cues'],'#00ffff'),(r['label_contexts'],'#ffff00')]:
        for row in group:
            l,t,a,b=row['box'];xy=(int(l*im.width),int(t*im.height),int(a*im.width),int(b*im.height));d.rectangle(xy,outline=color,width=3);d.text(xy[:2],row['id'].split('-')[-1],fill=color,stroke_width=1,stroke_fill='black')
    f=io.BytesIO();im.save(f,'JPEG',quality=90);e=html.escape
    lines=[]
    for row in r['label_contexts']:
        lines.append('<li>'+e(row['id'])+' | OCR: '+e(row['ocr_name'])+' | '+e(', '.join(x['name']+' ('+str(x['distance'])+')' for x in row['visual_neighbors']))+'</li>')
    return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><title>JARVIS V23</title><h1>V23 | Przegląd wskazówek wizualnych</h1><p>Błękitne ramki: krawędzie niebieskich powierzchni, nie liczba opakowań. Żółte: kontekst OCR. Podobieństwo obrazu nie potwierdza modelu; mniejszy dystans oznacza podobniejszy obraz.</p><img style="max-width:100%" src="data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()+'"><ul>'+''.join(lines)+'</ul></html>'

def execute(source,out,manifest=None,saved=False,query_box=None):
    source=Path(source);out=Path(out)
    if saved:src,old,_=read_saved(source)
    else:src,old=source,None
    if src.is_symlink() or not src.is_file() or src.stat().st_size>12*1024*1024:raise ValueError('Image too large')
    blob=src.read_bytes();r=report(blob,old,load(manifest) if manifest else (),query_box)
    payload=json.dumps(r,ensure_ascii=False,indent=2);visual=page(blob,r)
    out.mkdir(mode=0o700)
    try:
        (out/'visual.json').write_text(payload,encoding='utf-8');(out/'review.html').write_text(visual,encoding='utf-8')
        (out/'hashes.json').write_text(json.dumps({n:sha256((out/n).read_bytes()).hexdigest() for n in ('visual.json','review.html')}))
    except BaseException:
        import shutil;shutil.rmtree(out);raise
    return dict(cues=len(r['blue_edge_cues']),contexts=len(r['label_contexts']),physical_count_confirmed=False,visual_accuracy_verified=False)

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='mode',required=True)
    c=sub.add_parser('catalog');c.add_argument('source',type=Path);c.add_argument('--out',type=Path,required=True)
    for mode in ('image','saved'):
        a=sub.add_parser(mode);a.add_argument('source',type=Path);a.add_argument('--out',type=Path,required=True);a.add_argument('--references',type=Path);a.add_argument('--box',type=float,nargs=4,metavar=('L','T','R','B'))
    a=p.parse_args();verify(ROOT)
    result={'rows':write(a.source,a.out)} if a.mode=='catalog' else execute(a.source,a.out,a.references,a.mode=='saved',a.box)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
