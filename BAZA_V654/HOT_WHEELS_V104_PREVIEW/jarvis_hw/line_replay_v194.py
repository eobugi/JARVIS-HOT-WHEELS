"""Reproduce paired PSM11/PSM7 results from saved raw OCR; offline only."""
import argparse,json
from .workflow import read_input
from .transfer import write_new
from .crop_geometry_v186 import map_lines as baseline_map
from .line_geometry_v191 import map_lines as trial_map
from .line_compare_v192 import compare
from .line_diagnostics_v193 import summarize


def replay(blob,report,folder,baseline_dir,trial_dir,reference):
    a=baseline_map(blob,report,folder,baseline_dir);b=trial_map(blob,report,folder,trial_dir)
    c=compare(blob,report,a,b,reference)
    return dict(schema='jarvis-line-replay-v194',comparison=c,diagnostics=summarize(c),baseline_lines=len(a['lines']),trial_lines=len(b['lines']),independence_verified=False,automatic_promotion=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('photo','report','bundle','baseline','trial','reference','out'):p.add_argument('--'+n,required=True)
    a=p.parse_args();d=replay(read_input(a.photo),json.loads(read_input(a.report)),a.bundle,a.baseline,a.trial,json.loads(read_input(a.reference)));write_new(a.out,d);print(json.dumps({k:d['comparison'][k] for k in ('labels','baseline_exact','trial_exact','gained','lost')}))
if __name__=='__main__':main()
