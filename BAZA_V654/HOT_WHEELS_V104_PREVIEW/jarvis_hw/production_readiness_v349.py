"""Offline release acceptance. Never sends notifications or reads credentials."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from .release_verify_v212 import verify
from .smoke_environment_v225 import inspect_runtime
from .smoke_runner_v227 import child_env, run_task
from .smoke_cli_v234 import catalog_task
from .push_setup_v210 import assess

ROOT=Path(__file__).resolve().parents[2]

# V345: read-only integrity and runtime; manifest anchor is required from outside ZIP.
def preflight(anchor):
    if not isinstance(anchor,str) or not re.fullmatch('[a-f0-9]{64}',anchor):
        raise ValueError('External manifest anchor required')
    integrity=verify(ROOT,anchor)
    runtime=inspect_runtime()
    return integrity,runtime

# V346: distinct core dependencies and optional recognition dependencies.
def dependencies(runtime):
    return dict(core_ready=all(runtime[k] is True for k in ('python_supported','sqlite','tls_context')),
                apple_silicon=runtime['apple_silicon'] is True,
                optional_ocr={k:runtime[k] is True for k in ('pillow_available','tesseract_on_path','swift_on_path')},
                apple_vision_tested=False)

# V347: diagnostics do not infer entitlements or physical delivery from settings.
def service_status(integrity):
    step='verify_release'
    if integrity['complete'] is True:
        step=assess(json.loads((ROOT/'PUSHOVER_RESUME_V214.json').read_text()))['next_step']
    return dict(pushover_next_step=step,credentials_checked=False,physical_alarm_verified=False,
                normal_sound_verified=False,urgent_ack_verified=False,ebay_live_verified=False,
                ebay_entitlement_verified=False,sold_data_verified=False,network_used=False)

# V348: fixed child process with stripped environment, temporary working directory.
def business_task(timeout):
    if type(timeout) is not int or not 1<=timeout<=120:raise ValueError('Invalid timeout')
    result=dict(task='business',state='failed')
    app=Path(__file__).resolve().parents[1]
    launcher='import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module("jarvis_hw.production_worker_v349",run_name="__main__")'
    try:
        with tempfile.TemporaryDirectory(prefix='jarvis-business-') as d:
            p=subprocess.run([sys.executable,'-I','-B','-c',launcher,str(app)],cwd=d,env=child_env(d),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
            if p.returncode==0 and len(p.stdout)<=1024:
                x=json.loads(p.stdout)
                if isinstance(x,dict) and set(x)=={'task','passed','simulation'} and x['task']=='business' and x['passed'] is True and x['simulation'] is True:result['state']='passed'
    except subprocess.TimeoutExpired:result['state']='timeout'
    except (OSError,ValueError,TypeError,UnicodeError):pass
    return result

# V349: release readiness stays blocked even if all synthetic checks pass.
def run(anchor,*,timeout=45,include_catalog=False):
    if type(timeout) is not int or not 1<=timeout<=120 or type(include_catalog) is not bool:raise ValueError('Invalid options')
    integrity,runtime=preflight(anchor)
    deps=dependencies(runtime);services=service_status(integrity);tasks=[]
    plan=[('alarms',lambda:run_task('alarms',timeout)),('ebay',lambda:run_task('ebay',timeout)),('business',lambda:business_task(timeout))]
    if include_catalog:plan.append(('catalog',lambda:catalog_task(timeout)))
    if integrity['complete'] and deps['core_ready']:
        for name,execute in plan:
            t=execute();tasks.append(t)
            if t!={'task':name,'state':'passed'}:break
    passed=len(tasks)==len(plan) and all(t=={'task':name,'state':'passed'} for t,(name,_) in zip(tasks,plan))
    return dict(version='V349 PREVIEW PARTIAL',integrity=integrity,runtime=runtime,dependencies=deps,services=services,tasks=tasks,
                offline_passed=passed,m1_offline_reported=passed and deps['apple_silicon'],production_ready=False,
                remaining=['m1_review','physical_normal_alarm','physical_urgent_alarm','ebay_authorized_read','real_sold_prices','independent_ocr','browser_review','live_pipeline_and_scheduler'],
                network_used=False,notifications_sent=False,automatic_bid=False,purchase_approved=False)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--expected-manifest',required=True);p.add_argument('--timeout',type=int,default=45);p.add_argument('--include-catalog',action='store_true');a=p.parse_args(argv)
    try:
        r=run(a.expected_manifest,timeout=a.timeout,include_catalog=a.include_catalog)
        print(json.dumps(r,sort_keys=True,ensure_ascii=True));return 0 if r['offline_passed'] else 1
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        print('{"state":"local_error","details_omitted":true}');return 2


if __name__=='__main__':raise SystemExit(main())
