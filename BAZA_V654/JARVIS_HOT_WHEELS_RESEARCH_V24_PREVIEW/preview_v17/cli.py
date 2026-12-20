"""User-selected local files, isolated output, no account, database or network."""
import argparse,json,sys,tempfile,os,shutil
from pathlib import Path
from hashlib import sha256
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from verify_release import verify
from app.intake import image_type
from preview_v17.vocabulary import build
from preview_v17.scan import analyze
from preview_v17.review import page,template,decisions,validate,manual_rows
from preview_v17.research import queue,csv_bytes,page as research_page

def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def run_scan(paths,out,extra=None,development=False,recognizer=None,matcher=None,vocabulary=None,renderer=None,metadata=None):
    if not 1<=len(paths)<=8:raise ValueError('Wybierz 1 do 8 zdjęć')
    out=Path(out).absolute()
    if out.exists() or out.is_symlink():raise FileExistsError('Katalog wyniku już istnieje')
    if not out.parent.is_dir():raise ValueError('Katalog nadrzędny musi istnieć')
    vocab=build(extra,development) if vocabulary is None else vocabulary;seen=set();summary=[]
    # Stage all outputs, publish only after complete successful scan.
    with tempfile.TemporaryDirectory(prefix='.jarvis-scan-',dir=out.parent) as tmp:
        stage=Path(tmp)/'result';stage.mkdir(mode=0o700)
        for p in paths:
            p=Path(p)
            if not p.is_file() or p.stat().st_size>12*1024*1024:raise ValueError('Nieprawidłowy plik zdjęcia')
            b=p.read_bytes();digest=sha256(b).hexdigest()
            if digest in seen:raise ValueError('Powtórzone zdjęcie')
            seen.add(digest);r=analyze(b,vocab,recognizer,matcher=matcher);folder=stage/digest;folder.mkdir()
            if metadata is not None:r['processing_metadata']=metadata
            (folder/('source'+image_type(b))).write_bytes(b);dump(folder/'scan.json',r)
            (folder/'review.html').write_text((page if renderer is None else renderer)(r,b),encoding='utf-8');(folder/'review.csv').write_text(template(r),encoding='utf-8')
            (folder/'manual.csv').write_text('left;top;right;bottom;name;note\n',encoding='utf-8')
            dump(folder/'evidence_hashes.json',{q.name:sha256(q.read_bytes()).hexdigest() for q in (folder/('source'+image_type(b)),folder/'scan.json',folder/'review.html')})
            summary.append(dict(source=p.name,sha256=digest,folder=digest,labels=len(r['labels']),raw_lines=len(r['observations']),native_ocr=r['native_ocr']))
        dump(stage/'summary.json',dict(photos=summary,physical_count_confirmed=False,pricing_approved=False,development_vocabulary=development))
        # Reserve destination atomically, then move files; never overwrite existing path.
        out.mkdir(mode=0o700)
        try:
            for p in stage.iterdir():p.rename(out/p.name)
        except BaseException:
            shutil.rmtree(out);raise
    return summary

def run_review(folder):
    folder=Path(folder);r=json.loads((folder/'scan.json').read_text(encoding='utf-8'))
    sources=[p for p in folder.iterdir() if p.name in ('source.jpg','source.png','source.webp')]
    if len(sources)!=1:raise ValueError('Wymagane jedno źródło zdjęcia')
    hashes=json.loads((folder/'evidence_hashes.json').read_text())
    expected={sources[0].name,'scan.json','review.html'}
    if set(hashes)!=expected or any((folder/n).is_symlink() or sha256((folder/n).read_bytes()).hexdigest()!=hashes[n] for n in expected):raise ValueError('Zmienione źródło lub raport OCR')
    validate(r,sources[0].read_bytes());rows=decisions(r,(folder/'review.csv').read_text(encoding='utf-8-sig'))+manual_rows(r,(folder/'manual.csv').read_text(encoding='utf-8-sig'));q=queue(rows)
    # Write one self-contained immutable result, no overwrite.
    target=folder/'research';target.mkdir(mode=0o700)
    try:
        dump(target/'name_review.json',dict(source_sha256=r['source_sha256'],rows=rows,pricing_approved=False,variant_confirmed=False));(target/'search.csv').write_bytes(csv_bytes(q));(target/'search.html').write_text(research_page(q),encoding='utf-8')
    except BaseException:
        shutil.rmtree(target);raise
    return dict(reviewed_names=len(q),remaining=len(rows)-len(q),variant_confirmed=False,prices_approved=False)

def main():
    p=argparse.ArgumentParser(description='JARVIS V17 PREVIEW | lokalny przegląd etykiet');s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('scan');a.add_argument('photos',nargs='+',type=Path);a.add_argument('--out',required=True,type=Path);a.add_argument('--vocabulary',type=Path);a.add_argument('--development-vocabulary',action='store_true')
    a=s.add_parser('review');a.add_argument('folder',type=Path)
    args=p.parse_args();verify(ROOT)
    result=run_scan(args.photos,args.out,args.vocabulary,args.development_vocabulary) if args.cmd=='scan' else run_review(args.folder)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,RuntimeError) as e:print('Błąd:',e,file=sys.stderr);sys.exit(2)
