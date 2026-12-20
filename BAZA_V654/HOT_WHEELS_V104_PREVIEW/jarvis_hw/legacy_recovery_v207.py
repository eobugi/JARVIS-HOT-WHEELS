"""Prepare verified missing bytes in a NEW staging directory; never patch legacy code."""
import zipfile
from pathlib import Path
from .legacy_inventory_v206 import audit,digest,regular,manifest

def plan(legacy,located):
    r=audit(legacy)
    if r['release_sha256']!=located['release_sha256']:raise ValueError('Release changed')
    return dict(release_sha256=r['release_sha256'],items=[dict(path=x['path'],sha256=x['sha256'],candidates=located['matches'].get(x['sha256'],[])) for x in r['rows'] if x['state']=='missing'],other_issues=[x for x in r['rows'] if x['state'] not in ('missing','matching')])

def stage(legacy,source_root,dest,plan_data):
    legacy=Path(legacy);source_root=Path(source_root);dest=Path(dest)
    # Separate, new location, never within source or legacy trees.
    if dest.exists() or dest.is_symlink() or any(dest.resolve().is_relative_to(p.resolve()) for p in (legacy,source_root)):raise ValueError('Use a new external staging directory')
    r=audit(legacy)
    if r['release_sha256']!=plan_data['release_sha256']:raise ValueError('Release changed')
    missing={x['path']:x['sha256'] for x in r['rows'] if x['state']=='missing'};verified={};pending=[];seen=set()
    for x in plan_data['items']:
        n,h=x['path'],x['sha256']
        if n in seen or missing.get(n)!=h:raise ValueError('Unapproved recovery target')
        seen.add(n);raw=None
        for c in x['candidates']:
            file=c['file'];manifest(('0'*64+'  '+file).encode());p=regular(source_root,file)
            if c['member'] is None:
                if p.stat().st_size>64*1024*1024:raise ValueError('Source budget')
                candidate=p.read_bytes()
            else:
                with zipfile.ZipFile(p) as z:
                    infos=[i for i in z.infolist() if i.filename==c['member']]
                    if len(infos)!=1 or infos[0].file_size>64*1024*1024:raise ValueError('Invalid member')
                    candidate=z.read(infos[0])
            if digest(candidate)!=h:raise ValueError('Source changed')
            raw=candidate;break
        if raw is None:pending.append(n)
        else:verified[n]=raw
    if seen!=set(missing):raise ValueError('Incomplete recovery plan')
    dest.mkdir(mode=0o700,parents=False,exist_ok=False)
    for n,raw in verified.items():
        p=dest/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(raw)
    return dict(staged=sorted(verified),pending=pending,legacy_changed=False,release_complete=False,other_issues=plan_data['other_issues'])
