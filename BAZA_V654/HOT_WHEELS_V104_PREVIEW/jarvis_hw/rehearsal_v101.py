"""Explicit isolated restore rehearsal with verified coverage and task panel."""
import argparse,json
from pathlib import Path
from . import portable_sources_v92 as portable, source_registry_v94 as registry, restore_audit_v100 as audit, operator_v99 as operator
from .transfer import encoded,write_new
from .workflow import digest
from .revision_paths_v265 import checked_paths

def run(previous,out,*,parent_sha256,confirmation=None):
    if confirmation!='CONFIRM_LOCAL_REHEARSAL':raise ValueError('Explicit rehearsal confirmation required')
    reg=registry.verify(previous)
    if digest(encoded(reg))!=parent_sha256:raise ValueError('Wrong anchor')
    _,root=checked_paths((previous,out),reg['state']['specs'],writes=(1,))
    root.mkdir(mode=0o700);entries=[]
    for i,s in enumerate(reg['state']['specs']):
        pkg=root/f'capture_{i:03d}';rest=root/f'restore_{i:03d}'
        receipt=portable.capture(s,pkg,confirmed=True);anchor=receipt['package_sha256']
        portable.restore(pkg,rest,expected_sha256=anchor,confirmed=True)
        entries.append(dict(collection=s['id'],package=str(pkg),restored=str(rest),package_sha256=anchor))
    result=audit.audit(previous,entries,parent_sha256=parent_sha256)
    if registry.verify(previous)!=reg:raise ValueError('Original registry changed')
    panel=operator.build(result['specs']);report=dict(schema='jarvis-rehearsal-v101',audit=result,panel=panel,original_unchanged=True,activated=False,remote_actions=False)
    write_new(root/'report.json',report)
    with (root/'tasks.html').open('x',encoding='utf8') as f:f.write(operator.render(panel))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('registry');p.add_argument('--out',required=True);p.add_argument('--parent-sha256',required=True);p.add_argument('--confirmation',required=True);a=p.parse_args();r=run(a.registry,a.out,parent_sha256=a.parent_sha256,confirmation=a.confirmation);print(json.dumps({'complete':r['audit']['complete'],'collections':len(r['audit']['specs']),'activated':False}))
if __name__=='__main__':main()
