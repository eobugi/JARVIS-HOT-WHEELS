"""V229 smoke plus optional fixed offline valuation/catalog test, no live operations."""
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
from .smoke_runner_v227 import child_env
from .smoke_plan_v228 import run_smoke


def catalog_task(timeout=45):
    if type(timeout) is not int or not 1<=timeout<=120:raise ValueError('Invalid timeout')
    result={'task':'catalog','state':'failed'}
    try:
        with tempfile.TemporaryDirectory(prefix='jarvis-smoke-catalog-') as d:
            app=Path(__file__).resolve().parents[1]
            launcher='import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module("jarvis_hw.smoke_catalog_worker_v233",run_name="__main__")'
            p=subprocess.run([sys.executable,'-I','-B','-c',launcher,str(app)],cwd=d,env=child_env(d),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
            if p.returncode==0 and len(p.stdout)<=1024:
                x=json.loads(p.stdout)
                if x=={'task':'catalog','passed':True,'simulation':True} and x['passed'] is True and x['simulation'] is True:result['state']='passed'
    except subprocess.TimeoutExpired:result['state']='timeout'
    except (OSError,ValueError,TypeError,UnicodeError):pass
    return result

def run(expected_manifest,*,timeout=45,include_catalog=False):
    if type(timeout) is not int or not 1<=timeout<=120 or type(include_catalog) is not bool:raise ValueError('Invalid options')
    r=run_smoke(expected_manifest,timeout=timeout)
    r['catalog_requested']=include_catalog
    if include_catalog and r['smoke_passed'] is True:
        t=catalog_task(timeout);r['tasks'].append(t);r['smoke_passed']=t['state']=='passed'
    return r

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--expected-manifest',required=True);p.add_argument('--timeout',type=int,default=45);p.add_argument('--include-catalog',action='store_true');a=p.parse_args(argv)
    try:
        r=run(a.expected_manifest,timeout=a.timeout,include_catalog=a.include_catalog);print(json.dumps(r,ensure_ascii=True,sort_keys=True));return 0 if r['smoke_passed'] else 1
    except (OSError,ValueError,TypeError,KeyError):print('{"state":"local_error","details_omitted":true}');return 2
if __name__=='__main__':raise SystemExit(main())
