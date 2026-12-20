"""Run an explicit selection of reviewed groups; one process per group."""
import argparse,json
from pathlib import Path
from regression_suite_v259 import GROUPS,ROOT,group_run
from regression_guard_v261 import output_dir
from regression_coverage_v263 import summarize

def batch(groups,output,timeout=120):
    groups=tuple(groups)
    summarize(GROUPS,groups,{}) # validate before any write
    output=output_dir(output,ROOT,timeout)
    output.mkdir(mode=0o700,parents=False,exist_ok=False)
    results={}
    for group in groups:
        try:results[group]=group_run(group,output/group,timeout)
        except (OSError,ValueError):
            results[group]={'group':group,'result':{'state':'incomplete'},'process':{}}
    report=summarize(GROUPS,groups,results)
    with (output/'coverage.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group',choices=GROUPS,action='append',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--timeout',type=int,default=120)
    a=parser.parse_args()
    report=batch(a.group,a.output,a.timeout)
    print(json.dumps(report))
    return 0 if report['all_selected_passed'] else 1

if __name__=='__main__':raise SystemExit(main())
