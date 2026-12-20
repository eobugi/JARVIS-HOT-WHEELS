"""Opt-in V22 scan and reproducible replay with visible unknown OCR evidence."""
import argparse,base64,html,io,json
from pathlib import Path
from hashlib import sha256
from preview_v17.cli import run_scan
from preview_v17.review import page,validate
from preview_v17.scan import prepare
from preview_v16.layout_labels import overlap
from preview_v22.matcher import Matcher
from preview_v22.catalog import merge
from verify_release import verify
ROOT=Path(__file__).resolve().parents[1]

def read_saved(folder):
    folder=Path(folder)
    if folder.is_symlink():raise ValueError('Dowiązanie katalogu')
    src=[folder/n for n in ('source.png','source.jpg','source.webp') if (folder/n).is_file()]
    if len(src)!=1:raise ValueError('Brak jednoznacznego źródła')
    paths=[src[0],folder/'scan.json',folder/'review.html'];manifest=folder/'evidence_hashes.json'
    if any(p.is_symlink() for p in paths+[manifest]):raise ValueError('Dowiązanie źródła')
    hashes=json.loads(manifest.read_text())
    if set(hashes)!={p.name for p in paths} or any(sha256(p.read_bytes()).hexdigest()!=hashes[p.name] for p in paths):raise ValueError('Zmienione dane wejściowe')
    old=json.loads(paths[1].read_text());blob=src[0].read_bytes();validate(old,blob)
    _,parts=prepare(blob)
    if {n:list(b) for n,b,_ in parts}!=old['tiles']:raise ValueError('Niezgodny układ wycinków')
    return src[0],old,hashes['scan.json']

def report_page(report,blob,matcher,replay_hash=None):
    e=lambda v:html.escape(str(v),quote=True)
    im=validate(report,blob);w,h=im.size
    names=[r['name'] for r in report['vocabulary']]
    def crop(box,context=False):
        l,t,r,b=box;px=.085 if context else .02;up=.13 if context else .015;down=.025
        c=im.crop((max(0,int((l-px)*w)),max(0,int((t-up)*h)),min(w,int((r+px)*w)+1),min(h,int((b+down)*h)+1)))
        c.thumbnail((500,300));f=io.BytesIO();c.save(f,'JPEG',quality=90)
        return '<img width="260" src="data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()+'" alt="Obszar zdjęcia, może zawierać sąsiednie opakowania">'
    sections=['<h2>V22 | Ostrożna identyfikacja</h2><p>Źródło OCR: '+('ponowne przeliczenie raportu '+e(replay_hash) if replay_hash else ('Apple Vision' if report['native_ocr'] else 'podstawione dane testowe'))+'. Nie potwierdzono liczby sztuk ani wariantów. Słownik: '+str(len(names))+' nazw.</p>','<h3>Szerszy kontekst sugestii</h3><table>']
    for r in report['labels']:sections.append('<tr><td>'+e(r['id'])+'</td><td>'+crop(r['box'],True)+'</td><td>'+e(r['name'] or 'Konflikt')+'</td></tr>')
    sections.append('</table><h3>Odczyty bez dopasowania (nie są liczbą aut)</h3><p>Pokazano maksymalnie 100 odczytów z pewnością OCR co najmniej 0,5, niezwiązanych z proponowaną etykietą. Wszystkie pozostają w JSON.</p><table>')
    count=0
    for o in report['observations']:
        if o['confidence']<.5 or any(overlap(o['box'],r['box'])>=.5 for r in report['labels']):continue
        if count>=100:break
        a=matcher(o['text'],names);count+=1
        sections.append('<tr><td>'+crop(o['box'],True)+'</td><td>'+e(o['text'])+'</td><td>'+e(a['status'])+'</td><td>'+e(', '.join(x['name'] for x in a['alternatives']))+'</td></tr>')
    sections.append('</table>')
    # Replay does not claim a new execution or synthetic OCR.
    base=page(report,blob)
    if replay_hash:base=base.replace('TEST z podstawionym OCR','Ponowne przeliczenie zapisanego OCR')
    return base.replace('</html>',''.join(sections)+'</html>')

def execute(paths,out,extras=(),pilot=True,replay=False,recognizer=None):
    vocab=merge(extras,pilot);match=Matcher();replay_hash=None
    if replay:
        if len(paths)!=1 or recognizer is not None:raise ValueError('Replay wymaga jednego zapisanego raportu')
        src,old,replay_hash=read_saved(paths[0]);paths=[src]
        recognizer=lambda parts:old['raw_ocr']
    rows=run_scan(paths,out,recognizer=recognizer,matcher=match,vocabulary=vocab,renderer=lambda r,b:report_page(r,b,match,replay_hash),metadata=dict(matcher="conservative_v22",replayed=bool(replay),original_scan_sha256=replay_hash,original_native_ocr=old["native_ocr"] if replay else None))
    return dict(rows=rows,vocabulary=len(vocab),replayed=bool(replay),original_scan_sha256=replay_hash,matcher='conservative_v22',physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False)

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['scan','replay']);p.add_argument('paths',nargs='+',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--vocabulary',action='append',type=Path,default=[]);p.add_argument('--no-pilot',action='store_true');a=p.parse_args();verify(ROOT)
    print(json.dumps(execute(a.paths,a.out,a.vocabulary,not a.no_pilot,a.mode=='replay'),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
