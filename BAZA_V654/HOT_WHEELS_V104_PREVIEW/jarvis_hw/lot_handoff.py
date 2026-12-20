"""V41: transactional, multi-photo name review handoff to unchanged V18/V24 intake."""
import argparse,json,os,tempfile,shutil,sys
from pathlib import Path
from . import bridge
from .workflow import read_saved,read_input,digest
from .transfer import write_new
from .evidence import FLAGS

# Only the bundled, previously verified legacy tree. No caller-supplied executable path.
LEGACY=Path(__file__).resolve().parents[2]/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW'

def execute(entries,declared_quantity,out,*,consent=False):
    if consent is not True:raise ValueError('Explicit human review required')
    if type(declared_quantity) is not int or not 1<=declared_quantity<=1000 or not isinstance(entries,list) or not 1<=len(entries)<=8:raise ValueError('Invalid lot size')
    out=Path(out)
    if out.exists() or out.is_symlink():raise FileExistsError(out)
    seen=set()
    for e in entries:
        if not isinstance(e,dict) or set(e)!={'saved','replay','decisions'}:raise ValueError('Invalid handoff entry')
        s,_,_,_,_=read_saved(e['saved']);h=s['source_sha256']
        if h in seen:raise ValueError('Duplicate photo')
        seen.add(h)
        if out.resolve().is_relative_to(Path(e['saved']).resolve()) or out.resolve().is_relative_to(Path(e['replay']).resolve()):raise ValueError('Output inside source')
    if not out.parent.is_dir():raise ValueError('Output parent must exist')
    stage=Path(tempfile.mkdtemp(prefix='.jarvis-v41-',dir=out.parent));folders=[]
    try:
        for i,e in enumerate(entries,1):
            target=stage/f'review_{i:02d}';bridge.export_review(e['saved'],e['replay'],e['decisions'],target,LEGACY,consent=True);folders.append(target)
        sys.path.insert(0,str(LEGACY))
        from preview_v18.workflow import intake,variant_options,queue
        lot=intake(folders,declared_quantity)
        if any(r['status']!='pending' or r['code'] or r['evidence'] for r in lot['rows']):raise ValueError('Unexpected approved inventory')
        research=queue(lot)
        if research:raise ValueError('Unexpected eligible research')
        write_new(stage/'lot.json',lot);write_new(stage/'variant_candidates.json',variant_options(lot));write_new(stage/'handoff.json',dict(schema='jarvis-lot-handoff-v41',declared_quantity=declared_quantity,reviewed_names=sum(bool(r['reviewed_name']) for r in lot['rows']),pending_regions=len(lot['rows']),research_ready=0,photos=len(folders),**FLAGS))
        manifest=''.join(f'{digest(p.read_bytes())}  {p.relative_to(stage).as_posix()}\n' for p in sorted(stage.rglob('*')) if p.is_file());(stage/'MANIFEST.sha256').write_text(manifest,encoding='utf-8')
        # Reserve final path exclusively; rename into reservation would replace it, so copy with no-clobber.
        out.mkdir(mode=0o700)
        try:
            for p in sorted(stage.rglob('*')):
                dest=out/p.relative_to(stage)
                if p.is_dir():dest.mkdir(mode=0o700)
                else:
                    with dest.open('xb') as f:f.write(p.read_bytes())
            for line in manifest.splitlines():
                h,n=line.split('  ',1)
                if digest((out/n).read_bytes())!=h:raise ValueError('Output verification failed')
        except BaseException:
            shutil.rmtree(out);raise
    finally:shutil.rmtree(stage)
    return json.loads(read_input(out/'handoff.json'))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('entries');p.add_argument('--quantity',required=True,type=int);p.add_argument('--out',required=True);p.add_argument('--human-reviewed',action='store_true');a=p.parse_args();print(json.dumps(execute(json.loads(read_input(a.entries)),a.quantity,a.out,consent=a.human_reviewed)))
if __name__=='__main__':main()
