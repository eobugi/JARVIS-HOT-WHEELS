"""Explicit, offline regression groups. No live acceptance and no main-install writes."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from regression_process_v257 import run
from regression_result_v258 import classify
from regression_matrix_v260 import GROUPS as EXPANDED, validate_groups
from regression_guard_v261 import checked_suite, output_dir

ROOT=Path(__file__).resolve().parents[1]
GROUPS={'pty':('test_v135_139',36),'valuation':('test_v160_164',32),'recovery':('test_v240_244',34),'sqlite':('test_v245_249',29),'new':('test_v255_259',17),**EXPANDED,'audit264':('test_v260_264',15)}
GROUPS=validate_groups(GROUPS)


def worker(group,dest):
    # Python-level outbound guard; child fixture subprocesses inherit only minimal env.
    def guard(event,args):
        if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.sendto','socket.gethostbyaddr'):
            raise RuntimeError('offline regression')
    sys.addaudithook(guard)
    name,expected=GROUPS[group]
    sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
    suite,discovered=checked_suite(name,expected)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    payload={'ran':result.testsRun,'expected':discovered, 'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),'expected_failures':len(result.expectedFailures),'unexpected_successes':len(result.unexpectedSuccesses)}
    with open(dest,'x',encoding='utf-8') as f:json.dump(payload,f)
    return 0 if result.wasSuccessful() and payload['ran']==expected and not any(payload[k] for k in ('skipped','expected_failures','unexpected_successes')) else 1


def group_run(group,directory,timeout=120):
    if group not in GROUPS:raise ValueError('unknown group')
    directory=output_dir(directory, ROOT, timeout)
    directory.mkdir(mode=0o700,parents=False,exist_ok=False)
    result_path=directory/'result.json'
    with tempfile.TemporaryDirectory(prefix='jarvis-regression-',dir='/tmp') as tmp:
        env={'PATH':os.defpath,'HOME':tmp,'TMPDIR':tmp,'LANG':'C','PYTHONPATH':os.pathsep.join(map(str,(ROOT,ROOT/'tests'))),'PYTHONDONTWRITEBYTECODE':'1'}
        p=run([sys.executable,'-B',str(Path(__file__).resolve()),'--worker',group,'--result',str(result_path)],cwd=ROOT,env=env,log=directory/'test.log',timeout=timeout)
    out={'group':group,'process':p,'result':classify(p,result_path,GROUPS[group][1])}
    with open(directory/'summary.json','x',encoding='utf-8') as f:json.dump(out,f,indent=2)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--worker',choices=GROUPS);p.add_argument('--result');p.add_argument('--group',choices=GROUPS);p.add_argument('--output');p.add_argument('--timeout',type=int,default=120);a=p.parse_args()
    if a.worker and a.result and not a.group and not a.output:return worker(a.worker,a.result)
    if not a.group or not a.output or a.worker or a.result:p.error('use --group and --output')
    out=group_run(a.group,a.output,a.timeout);print(json.dumps(out));return 0 if out['result']['state']=='passed' else 1

if __name__=='__main__':raise SystemExit(main())
