"""Local CLI for the V110-V114 experiments, without native capture or external actions."""
import argparse,json
from pathlib import Path
from .workflow import read_input,digest
from .transfer import write_new,encoded
from .holdout_protocol_v110 import freeze,gate,evaluate
from .holdout_v48 import known_hashes,make_page
from .annotation import write_html
from .ocr_diagnostics_v111 import audit
from .orphan_review_v112 import propose
from .targeted_capture_v113 import render
from .segment_eval_v114 import annotation_page,evaluate as segments
from .rank import Catalog


def main():
    ap=argparse.ArgumentParser(description=__doc__);sub=ap.add_subparsers(dest='cmd',required=True)
    def p(name,args):
        s=sub.add_parser(name)
        for a in args:s.add_argument('--'+a,required=True)
        return s
    f=p('freeze',['root','catalog','out']);f.add_argument('--development-photo',action='append',required=True)
    for n in ('blind-labels','blind-segments'):p(n,['photo','out'])
    p('holdout',['root','freeze','freeze-sha256','scan','photo','reference','catalog','out'])
    p('diagnostics',['scan','report','out']);p('orphan-review',['scan','report','catalog','out']);p('targeted-capture',['scan','report','photo','out']);p('segment-eval',['proposals','reference','photo','out'])
    a=ap.parse_args();obj=lambda x:json.loads(read_input(x));cmd=a.cmd
    if cmd=='freeze':
        root=Path(a.root).resolve();paths=[str(x.relative_to(root)) for x in Path(__file__).resolve().parent.glob('*.py')]+[str(Path(a.catalog).resolve().relative_to(root)),str((Path(__file__).resolve().parents[1]/'known_development.json').relative_to(root))];blobs=[read_input(x) for x in a.development_photo];result=freeze(root,paths,known_hashes([digest(b) for b in blobs]),blobs);write_new(a.out,result);print('freeze_sha256='+digest(encoded(result)));return
    if cmd in ('blind-labels','blind-segments'):write_html(a.out,(make_page if cmd=='blind-labels' else annotation_page)(read_input(a.photo)));return
    if cmd=='holdout':r=evaluate(a.root,obj(a.freeze),a.freeze_sha256,obj(a.scan),read_input(a.photo),obj(a.reference),a.catalog)
    elif cmd=='diagnostics':r=audit(obj(a.scan),obj(a.report))
    elif cmd=='orphan-review':r=propose(obj(a.scan),obj(a.report),Catalog(a.catalog))
    elif cmd=='targeted-capture':
        r=render(obj(a.scan),obj(a.report),read_input(a.photo),a.out);print(json.dumps(dict(regions=len(r['regions']),files=len(r['files']))));return
    else:r=segments(obj(a.proposals),obj(a.reference),read_input(a.photo))
    write_new(a.out,r)
if __name__=='__main__':main()
