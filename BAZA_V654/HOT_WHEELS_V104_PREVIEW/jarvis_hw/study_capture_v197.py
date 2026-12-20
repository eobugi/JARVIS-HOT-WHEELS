"""Local paired engine capture. No network; raw evidence retained, fixture provenance separate."""
import json,os,platform,subprocess,tempfile
from pathlib import Path
from .study_freeze_v195 import ROOT,SWIFT
from .study_seal_v196 import check,canonical
from .workflow import digest,read_input
from .transfer import encoded,write_new
from .tesseract_v116 import decode_tsv
from .evidence import FLAGS,validate_observations

def decode(engine,raw,size):
    if engine=='tesseract':lines=decode_tsv(raw,[{'file':'input.png','size':size}])[0]['lines']
    elif engine=='vision':
        d=json.loads(raw)
        if not isinstance(d,list) or len(d)!=1 or d[0].get('file')!='input.png' or d[0].get('error') is not None:raise ValueError('Vision image error or wrong file')
        lines=d[0]['lines']
    else:raise ValueError('Unknown engine')
    scan=dict(schema='jarvis-label-scan-v1',source_sha256='0'*64,width=size[0],height=size[1],observations=[dict(text=x['text'],box=x['box'],confidence=x['confidence'],tile='whole') for x in lines],**FLAGS)
    validate_observations(scan)
    return scan['observations']

def capture(plan,anchor,sealed,seal_hash,pairs,index,engine,out,*,confirm=False,after_priority=False,fixture=None):
    check(plan,anchor,sealed,seal_hash,pairs)
    if type(index) is not int or not 0<=index<len(pairs) or engine not in ('tesseract','vision'):raise ValueError('Invalid capture request')
    if confirm is not True:raise ValueError('Explicit local OCR consent required')
    if fixture is not None and sealed['kind']!='synthetic':raise ValueError('Fixture requires synthetic cohort')
    if fixture is None and engine=='vision' and (platform.system()!='Darwin' or after_priority is not True):raise RuntimeError('macOS and prior M1 alarm/eBay reception required')
    png,size=canonical(pairs[index][0]);out=Path(out);out.mkdir(mode=0o700,exist_ok=False)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'input.png';p.write_bytes(png)
        if fixture is not None:raw,err,version,rc=fixture(engine,p);mode='fixture'
        else:
            env=dict(os.environ,OMP_THREAD_LIMIT='1')
            cmd=['tesseract',str(p),'stdout','-l','eng','--psm','11','tsv'] if engine=='tesseract' else ['/usr/bin/swift',str(ROOT/SWIFT),str(p)]
            version_cmd=['tesseract','--version'] if engine=='tesseract' else ['/usr/bin/swift','--version']
            version=subprocess.run(version_cmd,capture_output=True,check=True,timeout=20,env=env).stdout.decode().strip()
            r=subprocess.run(cmd,capture_output=True,timeout=180,env=env);raw,err,rc=r.stdout,r.stderr,r.returncode;mode='local_process'
    (out/'raw.bin').write_bytes(raw);(out/'stderr.txt').write_bytes(err)
    if rc!=0:raise RuntimeError('OCR process failed; raw retained')
    lines=decode(engine,raw,size)
    meta=dict(schema='jarvis-study-capture-v197',seal_sha256=seal_hash,index=index,engine=engine,mode=mode,engine_version=version,platform=platform.system(),png_sha256=digest(png),raw_sha256=digest(raw),stderr_sha256=digest(err),line_count=len(lines),native_vision_claim=engine=='vision' and mode=='local_process')
    write_new(out/'metadata.json',meta);return meta

def load(sealed,seal_hash,index,engine,out):
    out=Path(out)
    if out.is_symlink():raise ValueError('Symlink result')
    meta=json.loads(read_input(out/'metadata.json'));raw=read_input(out/'raw.bin');err=read_input(out/'stderr.txt')
    row=sealed['photos'][index]
    expected=dict(schema='jarvis-study-capture-v197',seal_sha256=seal_hash,index=index,engine=engine,png_sha256=row['png_sha256'],raw_sha256=digest(raw),stderr_sha256=digest(err))
    if any(meta.get(k)!=v for k,v in expected.items()) or meta.get('mode') not in ('fixture','local_process') or meta.get('native_vision_claim') is not (engine=='vision' and meta['mode']=='local_process') or (meta['native_vision_claim'] and meta.get('platform')!='Darwin'):raise ValueError('Capture evidence mismatch')
    lines=decode(engine,raw,row['size'])
    if meta.get('line_count')!=len(lines):raise ValueError('Line count mismatch')
    return meta,lines
