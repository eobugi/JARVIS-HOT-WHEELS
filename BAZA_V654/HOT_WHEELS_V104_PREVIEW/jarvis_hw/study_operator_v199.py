"""Local CLI for the prospective paired study, separate from production and alarms."""
import argparse,json
from pathlib import Path
from .workflow import read_input,digest
from .transfer import encoded,write_new
from .annotation import write_html
from .holdout_v48 import make_page
from .study_freeze_v195 import freeze
from .study_seal_v196 import seal
from .study_capture_v197 import capture
from .study_score_v198 import compare

def read(p):return json.loads(read_input(p))
def pairs(paths):return [(read_input(a),read(b)) for a,b in paths]
def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('freeze');a.add_argument('--out',required=True)
    a=s.add_parser('annotate');a.add_argument('photo');a.add_argument('--out',required=True)
    for name in ('seal','capture','score'):
        a=s.add_parser(name);a.add_argument('--plan',required=True);a.add_argument('--anchor',required=True);a.add_argument('--pair',nargs=2,action='append',required=True);a.add_argument('--out',required=True)
        if name!='seal':a.add_argument('--seal',required=True);a.add_argument('--seal-hash',required=True)
        if name=='capture':a.add_argument('--index',type=int,required=True);a.add_argument('--engine',choices=('tesseract','vision'),required=True);a.add_argument('--confirm-local-ocr',action='store_true');a.add_argument('--after-m1-priority',action='store_true')
        if name=='score':a.add_argument('--capture-pair',nargs=2,action='append',required=True)
    a=p.parse_args()
    if a.cmd=='annotate':write_html(a.out,make_page(read_input(a.photo)));return
    if a.cmd=='freeze':d=freeze()
    elif a.cmd=='seal':d=seal(read(a.plan),a.anchor,pairs(a.pair))
    elif a.cmd=='capture':
        d=capture(read(a.plan),a.anchor,read(a.seal),a.seal_hash,pairs(a.pair),a.index,a.engine,a.out,confirm=a.confirm_local_ocr,after_priority=a.after_m1_priority);print(d['line_count']);return
    else:d=compare(read(a.plan),a.anchor,read(a.seal),a.seal_hash,pairs(a.pair),a.capture_pair)
    write_new(a.out,d);print(digest(encoded(d)))
if __name__=='__main__':main()
