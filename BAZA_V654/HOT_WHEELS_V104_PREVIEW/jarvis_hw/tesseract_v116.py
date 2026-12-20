"""Optional offline Tesseract experiment on the existing V113 PNGs, not Apple Vision."""
import csv,io,os,subprocess,tempfile
from collections import defaultdict
from pathlib import Path
from .workflow import digest
from .transfer import encoded
from .targeted_import_v115 import verify,import_results


def decode_tsv(raw,files):
    rd=csv.DictReader(io.StringIO(raw.decode('utf-8')),delimiter='\t',quoting=csv.QUOTE_NONE)
    required='level page_num block_num par_num line_num left top width height conf text'.split()
    if not rd.fieldnames or not set(required)<=set(rd.fieldnames):raise ValueError('Wrong TSV columns')
    pages=set();lines=defaultdict(list)
    for r in rd:
        if None in r or any(r[k] is None for k in required):raise ValueError('Invalid TSV row')
        page=int(r['page_num']);level=int(r['level'])
        if not 1<=page<=len(files):raise ValueError('Invalid page')
        if level==1:
            if page in pages or [int(r['width']),int(r['height'])]!=files[page-1]['size']:raise ValueError('Page dimensions mismatch')
            pages.add(page)
        if level!=5 or not r['text'].strip():continue
        w,h=files[page-1]['size'];x,y,W,H=[int(r[k]) for k in ('left','top','width','height')];c=float(r['conf'])
        if not 0<=c<=100 or not(0<=x<x+W<=w and 0<=y<y+H<=h):raise ValueError('Invalid word geometry/confidence')
        k=(page,int(r['block_num']),int(r['par_num']),int(r['line_num']));lines[k].append((r['text'].strip(),c/100,[x/w,y/h,(x+W)/w,(y+H)/h]))
    if pages!=set(range(1,len(files)+1)):raise ValueError('Missing OCR pages')
    result=[dict(file=f['file'],lines=[]) for f in files]
    for k,words in sorted(lines.items()):
        b=[min(a[2][0] for a in words),min(a[2][1] for a in words),max(a[2][2] for a in words),max(a[2][3] for a in words)]
        result[k[0]-1]['lines'].append(dict(text=' '.join(a[0] for a in words),confidence=min(a[1] for a in words),box=b))
    return result


def execute(scan,report,folder,out,exe='/usr/bin/tesseract'):
    p=verify(scan,report,folder);folder=Path(folder).resolve();out=Path(out)
    if out.exists():raise FileExistsError(out)
    out.mkdir(parents=True);env=dict(os.environ,OMP_THREAD_LIMIT='1')
    version=subprocess.run([exe,'--version'],capture_output=True,check=True,timeout=15,env=env).stdout.decode().splitlines()[0]
    if any('\n' in str(folder/f['file']) for f in p['files']):raise ValueError('Newline in path')
    with tempfile.TemporaryDirectory() as t:
        q=Path(t)/'images.txt';q.write_text(''.join(str(folder/f['file'])+'\n' for f in p['files']))
        r=subprocess.run([exe,str(q),'stdout','-l','eng','--psm','11','tsv'],capture_output=True,timeout=180,env=env)
    (out/'raw.tsv').write_bytes(r.stdout);(out/'stderr.txt').write_bytes(r.stderr)
    r.check_returncode();rows=decode_tsv(r.stdout,p['files']);receipt=import_results(scan,p,rows,'tesseract')
    meta=dict(engine=version,language='eng',psm=11,plan_sha256=digest(encoded(p)),raw_sha256=digest(r.stdout),images=len(p['files']),lines=sum(len(x['lines']) for x in rows),apple_vision=False)
    for n,v in [('rows',rows),('receipt',receipt),('metadata',meta)]: (out/(n+'.json')).write_bytes(encoded(v)+b'\n')
    return meta
