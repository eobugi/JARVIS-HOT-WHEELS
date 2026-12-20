"""Local CLI for source recovery, registry revisions, confirmed event commits and task reports."""
import argparse,json
from pathlib import Path
from . import portable_sources_v92 as portable,event_commit_v93 as commit,source_registry_v94 as registry,operational_tasks_v95 as tasks,portfolio_event_v90 as events,portfolio_v91 as portfolio
from .transfer import encoded,write_new
from .workflow import digest,read_input
from .revision_paths_v265 import checked_paths


def read(p):return json.loads(read_input(p))

def advance(specs,draft,preview_sha256,revision_out,registry_previous,registry_out,*,expected_parent_sha256,confirmation=None):
    if confirmation!='CONFIRM_NEW_LOCAL_REVISION': raise ValueError('Explicit local revision confirmation required')
    prev=registry.verify(registry_previous)
    if digest(encoded(prev))!=expected_parent_sha256 or registry.snapshot(specs)!=prev['state']: raise ValueError('Registry does not bind to selected sources')
    _,revision_out,registry_out=checked_paths((registry_previous,revision_out,registry_out),specs,writes=(1,2))
    if registry_out.exists() or revision_out.exists(): raise FileExistsError('Revision destination exists')
    result=commit.commit(specs,draft,revision_out,expected_preview_sha256=preview_sha256,confirmation=confirmation)
    reg=registry.extend(registry_previous,result['specs'],registry_out,expected_parent_sha256=expected_parent_sha256,confirmed=True)
    return dict(commit=result,registry=reg,tasks=tasks.build(reg['state']['specs']),remote_actions=False)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('capture','restore','register','tasks','dashboard','prepare','preview','advance'):
        s=sub.add_parser(cmd);s.add_argument('source');s.add_argument('--out',required=True)
        if cmd in ('capture','restore','register'):s.add_argument('--confirmed-local',action='store_true')
        if cmd=='restore':s.add_argument('--anchor',required=True)
        if cmd=='prepare':s.add_argument('--collection',required=True);s.add_argument('--event',required=True)
        if cmd in ('preview','advance'):s.add_argument('--draft',required=True)
        if cmd=='preview':s.add_argument('--confirmed-local',action='store_true')
        if cmd=='advance':
            for flag in ('preview-sha256','revision-out','registry-previous','parent-sha256','confirmation'):s.add_argument('--'+flag,required=True)
    a=p.parse_args(argv);c=a.command
    if c=='capture':r=portable.capture(read(a.source),a.out,confirmed=a.confirmed_local)
    elif c=='restore':r=portable.restore(a.source,a.out,expected_sha256=a.anchor,confirmed=a.confirmed_local)
    elif c=='register':r=registry.create(read(a.source),a.out,confirmed=a.confirmed_local)
    elif c=='tasks':r=tasks.export(read(a.source),a.out)
    elif c=='dashboard':r=portfolio.export(read(a.source),a.out)
    elif c=='prepare':r=events.prepare(read(a.source),a.collection,read(a.event));write_new(a.out,r)
    elif c=='preview':
        if not a.confirmed_local: raise ValueError('Explicit local preview confirmation required')
        preview,token=commit.preview_token(read(a.source),read(a.draft));r=dict(preview=preview,preview_sha256=token);write_new(a.out,r)
    else:r=advance(read(a.source),read(a.draft),a.preview_sha256,a.revision_out,a.registry_previous,a.out,expected_parent_sha256=a.parent_sha256,confirmation=a.confirmation)
    print(json.dumps(r,ensure_ascii=False))
    return r
if __name__=='__main__':main()
