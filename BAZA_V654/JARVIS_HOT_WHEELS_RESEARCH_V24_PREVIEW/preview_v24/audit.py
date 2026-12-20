"""Read-only comparison of two saved scans of identical OCR evidence."""
import argparse,base64,html,io,json,shutil
from pathlib import Path
from hashlib import sha256
from PIL import ImageDraw
from preview_v22.workflow import read_saved
from preview_v16.layout_labels import overlap
from preview_v15.name_match import compact
from app.group_photo import open_photo
from verify_release import verify
ROOT=Path(__file__).resolve().parents[1]

def compare(old,new):
    if any(old[k]!=new[k] for k in ('source_sha256','raw_ocr','tiles')):raise ValueError('Różne dane OCR lub źródło')
    if {compact(r['name']) for r in old['vocabulary']}!={compact(r['name']) for r in new['vocabulary']}:raise ValueError('Różne słowniki')
    a,b=old['labels'],new['labels'];links=[[j for j,y in enumerate(b) if overlap(x['box'],y['box'])>=.5] for x in a]
    back=[[i for i,js in enumerate(links) if j in js] for j in range(len(b))];rows=[];used=set()
    def add(x,y,status):
        rows.append(dict(id=f'A{len(rows)+1:04d}',box=(y or x)['box'],legacy_candidate=x['name'] if x else '',strict_candidate=y['name'] if y else '',legacy_ocr=x['text'] if x else '',strict_ocr=y['text'] if y else '',status=status,confirmed=False,pricing_approved=False))
    for i,x in enumerate(a):
        js=links[i]
        if not js:add(x,None,'manual_only')
        elif len(js)!=1 or len(back[js[0]])!=1:add(x,None,'position_conflict')
        else:
            j=js[0];y=b[j];used.add(j)
            add(x,y,'agrees' if x['name'] and compact(x['name'])==compact(y['name']) else 'name_conflict')
    for j,y in enumerate(b):
        if j not in used:add(None,y,'position_conflict' if back[j] else 'strict_only')
    return dict(schema='jarvis-audit-v24',source_sha256=old['source_sha256'],rows=rows,counts={s:sum(r['status']==s for r in rows) for s in ('agrees','manual_only','name_conflict','position_conflict','strict_only')},physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False)

def page(blob,report):
    im=open_photo(blob);w,h=im.size;e=lambda s:html.escape(str(s),quote=True)
    def enc(img):
        f=io.BytesIO();img.save(f,'JPEG',quality=90);return 'data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()
    overview=im.copy();overview.thumbnail((1400,1400));draw=ImageDraw.Draw(overview);rows=[]
    for r in report['rows']:
        l,t,rr,b=r['box'];color='#00ff66' if r['status']=='agrees' else '#ffaa00';xy=(int(l*overview.width),int(t*overview.height),int(rr*overview.width),int(b*overview.height));draw.rectangle(xy,outline=color,width=3);draw.text((xy[0],max(0,xy[1]-14)),r['id'],fill=color,stroke_width=1,stroke_fill='black')
        crop=im.crop((max(0,int((l-.08)*w)),max(0,int((t-.12)*h)),min(w,int((rr+.08)*w)+1),min(h,int((b+.025)*h)+1)));crop.thumbnail((480,320))
        rows.append('<tr><td>'+e(r['id'])+'</td><td><img width="250" src="'+enc(crop)+'"></td>'+''.join('<td>'+e(r[k])+'</td>' for k in ('legacy_candidate','strict_candidate','legacy_ocr','strict_ocr','status'))+'</tr>')
    return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><title>JARVIS V24 audyt</title><style>body{font:16px system-ui;margin:1rem}img{max-width:100%;height:auto}td,th{padding:.5rem;border-bottom:1px solid #ccc;text-align:left}table{border-collapse:collapse}</style><h1>V24 | Porównanie sugestii</h1><p>Zielone: zgodność obu metod, nie potwierdzenie. Pomarańczowe: ręczna kontrola. Żadna nazwa nie jest zatwierdzona. Brak wyceny i liczenia sztuk.</p><img src="'+enc(overview)+'"><table><tr><th>ID</th><th>Kontekst</th><th>V21.2</th><th>V22/V23</th><th>OCR V21.2</th><th>OCR V22/V23</th><th>Status</th></tr>'+''.join(rows)+'</table></html>'

def execute(old_folder,new_folder,out):
    src,a,ah=read_saved(old_folder);_,b,bh=read_saved(new_folder)
    if b.get('processing_metadata',{}).get('original_scan_sha256')!=ah:raise ValueError('Brak potwierdzonego związku raportów')
    r=compare(a,b);r.update(old_scan_sha256=ah,new_scan_sha256=bh)
    text=page(src.read_bytes(),r);out=Path(out);out.mkdir(mode=0o700)
    try:
        (out/'audit.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8');(out/'review.html').write_text(text,encoding='utf-8')
    except BaseException:shutil.rmtree(out);raise
    return dict(counts=r['counts'],rows=len(r['rows']),physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False)

def main():
    p=argparse.ArgumentParser();p.add_argument('old',type=Path);p.add_argument('new',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();verify(ROOT);print(json.dumps(execute(a.old,a.new,a.out),ensure_ascii=False))
if __name__=='__main__':main()
