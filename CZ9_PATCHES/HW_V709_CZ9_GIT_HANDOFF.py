#!/usr/bin/env python3
"""CZ9 Git handoff, using the existing M4 main history.

Run outside the pilot. No initial clone, remote configuration, installation,
automatic commit, forced push, reset, or production access. Network operations
require an already explicitly approved and configured 'joanna-sync' remote.
The M4 SSD backup is separate. --self-test uses disposable local Git repos.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ANCHOR = '44aab615aaff79890a61b29e94146c9df8aae4fa'
REMOTE = 'joanna-sync'
BRANCH = 'refs/heads/main'
ROOT = Path.home()/'Downloads/JARVIS HOT WHEELS'
REPO = ROOT/'REPO_HOT_WHEELS_PARTIAL'
SSD_MOUNT = Path('/Volumes/Extreme SSD')
SSD_REPO = SSD_MOUNT/'JOANNA/JARVIS HOT WHEELS/REPO_HOT_WHEELS_PARTIAL.git'
STATE = 'CZ9_MACHINE_STATE'
SCHEMA = 'joanna-hot-wheels-machine-state-v1'
PREFLIGHT_SHA = '76d9247a1f86c38db09c502b5e2c41a965309284579a5fbb0c9bf19a8d6778fc'
DEPS = ('PIL','numpy','scipy','cv2','rapidfuzz')
PATCHES = {
 'HW_V709_CZ9_COMMONS_FIX.patch':'a3c30570cf22e7b275f59642540d63b9c9ed6485b9ed4fc5df5978052db49826',
 'HW_V709_CZ9_RETRY_RECON_R1.patch':'f9d2f1782a4846e56949bfdce6dd4ddbd246784af5b8696641a1e4342d6c5ecb',
 'HW_V709_CZ9_VISUAL_RECON_R2.patch':'d1f5c3fb0aac3d0f9648c523bc21ebd05d40475ab6bc189a3427d5ce9b4f3de1',
 'HW_V709_CZ9_BODY_RECON_R3.patch':'eb50e876c6df0a832fb8f0d9e6618625a6caeb857f7a5c1441570174ba3efdff',
 'HW_V709_CZ9_REFERENCE_CURATION_R4.patch':'32ab7dff4caee785c32ca80e0e44cb52b8e2cf3042aca990309a4e53a4c7725e',
 'HW_V709_CZ9_CURATED_PHOTO_REVIEW_R5.patch':'65e0066daf7d2e735ebebf2f8fb2efbe7962caf769a6552a1a1ae868b538bfc1',
 'HW_V709_CZ9_COLLECTION_HOLDOUT_R6.patch':'09de743df8e241fcbb9d2aacdc09f030c77dedc957d9059bc6730ff3439ec47f',
 'HW_V709_CZ9_COLLECTION_COHORT_R7.patch':'fdc49e3d300a3974fc7b9467c122e3a63cd057fb1232dd6b5ab1ccf6b7c0405e',
 'HW_V709_CZ9_ASSEMBLE.py':'d0f1450e70b4e3a69305d5e5af815d73fb73588c363d5b031c5a5037d1cd6144',
 'HW_V709_CZ9_PREFLIGHT.py':PREFLIGHT_SHA,
}
# Conservative upload guard, not a proof that a repository contains no secrets.
BLOCK_SUFFIX = {'.zip','.7z','.rar','.tar','.gz','.bz2','.xz','.bundle','.dmg','.pkg',
 '.db','.sqlite','.sqlite3','.safetensors','.pt','.pth','.onnx','.gguf','.bin',
 '.jpg','.jpeg','.png','.webp','.gif','.heic','.tiff','.mp4','.mov','.wav','.mp3',
 '.pem','.p12','.pfx','.key'}
BLOCK_PARTS = {'.env','.venv','venv','__pycache__','.ssh','.aws','.config',
 'node_modules','credentials','secrets','passwords','id_rsa','id_ed25519'}
MAX_NEW_BLOB = 1_000_000

class Refusal(Exception): pass

def sha(raw): return hashlib.sha256(raw).hexdigest()

def run(args,cwd=None,ok=(0,),timeout=120):
    # Do not echo stderr or URLs: git can include authentication material.
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0')
    try:
        r=subprocess.run([str(x) for x in args],cwd=cwd,env=env,
                         capture_output=True,timeout=timeout)
    except (OSError,subprocess.TimeoutExpired) as e:
        raise Refusal(f'Command unavailable or timed out: {Path(str(args[0])).name}') from e
    if r.returncode not in ok:
        raise Refusal(f'Command failed: {Path(str(args[0])).name}, exit {r.returncode}; inspect locally')
    return r

def git(repo,*args,ok=(0,),timeout=120):
    return run(['git','-C',repo,*args],ok=ok,timeout=timeout)

def val(repo,*args):
    return git(repo,*args).stdout.decode('utf-8','strict').strip()

def ancestor(repo,a,b):
    return git(repo,'merge-base','--is-ancestor',a,b,ok=(0,1)).returncode==0

def check_repo(repo,anchor=ANCHOR):
    repo=Path(repo).absolute()
    if not repo.is_dir() or repo.is_symlink():raise Refusal('Expected existing real repository directory')
    if Path(val(repo,'rev-parse','--show-toplevel')).resolve()!=repo.resolve():
        raise Refusal('Not repository root')
    if val(repo,'symbolic-ref','HEAD')!=BRANCH:raise Refusal('Switch to the existing main branch manually')
    if val(repo,'rev-parse','--is-shallow-repository')!='false':
        raise Refusal('Shallow repository not accepted')
    head=val(repo,'rev-parse','HEAD')
    if not ancestor(repo,anchor,head):raise Refusal('Wrong shared history (known M4 anchor absent)')
    return repo,head

def clean(repo):
    if git(repo,'status','--porcelain=v1','--untracked-files=normal').stdout:
        raise Refusal('Uncommitted or untracked changes; preserve and commit approved paths first')

def file_state(repo,name,expected):
    path='CZ9_PATCHES/'+name
    r=git(repo,'show','HEAD:'+path,ok=(0,128))
    if r.returncode: return 'missing'
    return 'verified' if sha(r.stdout)==expected else 'mismatch'

def check_remote(repo):
    fetch=val(repo,'remote','get-url','--all',REMOTE).splitlines()
    push=val(repo,'remote','get-url','--push','--all',REMOTE).splitlines()
    if len(fetch)!=1 or fetch!=push:raise Refusal('Separate or multiple push destinations prohibited')
    url=fetch[0]
    # Do not accept inline credentials, query strings, or arbitrary git helpers.
    if '://' in url:
        from urllib.parse import urlsplit
        u=urlsplit(url)
        if u.scheme not in ('https','ssh','file') or u.password or u.query or u.fragment or (u.scheme=='https' and u.username):
            raise Refusal('Unsupported or credential-bearing remote URL')
    elif '::' in url or url.startswith('-'):
        raise Refusal('Unsupported remote helper')
    from urllib.parse import unquote
    if 'Extreme SSD' in unquote(url):
        raise Refusal('The SSD backup is not the M1/M4 sync remote')
    # No URL in logs or JSON.
    return REMOTE

def fetch_peer(repo,anchor):
    check_remote(repo)
    git(repo,'fetch','--no-tags','--no-recurse-submodules',REMOTE,BRANCH,timeout=300)
    peer=val(repo,'rev-parse','FETCH_HEAD')
    if not ancestor(repo,anchor,peer):raise Refusal('Remote main has unrelated history')
    return peer

def suspicious(path):
    from pathlib import PurePosixPath
    p=PurePosixPath(path.lower())
    return (p.suffix in BLOCK_SUFFIX or any(x in BLOCK_PARTS or x.startswith('.env.') or
                x.startswith('.venv') for x in p.parts)
            or any(x in p.name for x in ('credentials','private_key','password','secret','token')))

def scan_history(repo,head,base=None):
    revs=[head]+(['^'+base] if base else [])
    # Inspect all introduced commit paths, not just the final tree.
    paths=set(x.decode('utf-8','surrogateescape') for x in
       git(repo,'log','-m','--format=','--name-only','-z',*revs,'--',timeout=300).stdout.split(b'\0') if x.strip())
    risky=sum(suspicious(p.strip()) for p in paths)
    ids=git(repo,'rev-list','--objects','--no-object-names',*revs,timeout=300).stdout
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0',GIT_OPTIONAL_LOCKS='0')
    r=subprocess.run(['git','-C',str(repo),'cat-file','--batch-check=%(objecttype) %(objectsize)'],
                     input=ids,capture_output=True,env=env,timeout=300)
    if r.returncode:raise Refusal('Unable to inspect Git objects')
    sizes=[]
    for line in r.stdout.splitlines():
        fields=line.split()
        if len(fields)!=2 or not fields[1].isdigit():raise Refusal('Unexpected Git object metadata')
        if fields[0]==b'blob':sizes.append(int(fields[1]))
    return dict(paths=len(paths),risk_path_count=risky,blob_count=len(sizes),
                large_blob_count=sum(n>MAX_NEW_BLOB for n in sizes),largest_blob=max(sizes,default=0),
                secret_content_audit_completed=False)

def audit(repo,device,anchor=ANCHOR):
    repo,head=check_repo(repo,anchor)
    result=dict(device=device,head=head,anchor=anchor,clean=not bool(git(repo,'status','--porcelain=v1','--untracked-files=normal').stdout),
        shared_remote_configured=REMOTE in val(repo,'remote').splitlines(),
        committed_artifacts={name:file_state(repo,name,h) for name,h in PATCHES.items()})
    if device=='M4':
        result['ssd_mounted']=os.path.ismount(SSD_MOUNT)
        if result['ssd_mounted'] and SSD_REPO.is_dir():
            try:
                backup=val(SSD_REPO,'rev-parse',BRANCH)
                result.update(ssd_head=backup,ssd_matches_head=backup==head)
            except Refusal: result['ssd_matches_head']=False
        else:result['ssd_matches_head']=None
    return result

def receive(repo,anchor=ANCHOR):
    repo,head=check_repo(repo,anchor)
    clean(repo)
    peer=fetch_peer(repo,anchor)
    if head==peer:return dict(status='already_equal',head=head)
    if ancestor(repo,peer,head):return dict(status='local_ahead_publish_needed',head=head,peer=peer)
    if not ancestor(repo,head,peer):raise Refusal('Diverged history; manual review required; no rebase or reset')
    clean(repo)
    git(repo,'merge','--ff-only','--no-edit',peer)
    new=val(repo,'rev-parse','HEAD')
    if new!=peer:raise Refusal('Unexpected post-merge HEAD')
    clean(repo)
    return dict(status='received',head=new,previous=head)

def publish(repo,anchor=ANCHOR):
    repo,head=check_repo(repo,anchor)
    clean(repo)
    peer=fetch_peer(repo,anchor)
    if peer==head:return dict(status='already_equal',head=head)
    if not ancestor(repo,peer,head):raise Refusal('Remote not ancestor; receive or resolve divergence first')
    scan=scan_history(repo,head,peer)
    if scan['risk_path_count'] or scan['large_blob_count']:
        raise Refusal('New commits contain restricted paths or oversized blobs; review locally')
    clean(repo)
    if val(repo,'rev-parse','HEAD')!=head:raise Refusal('HEAD changed during review')
    check_remote(repo)
    git(repo,'push','--no-follow-tags',REMOTE,f'{head}:{BRANCH}',timeout=300)
    actual=val(repo,'ls-remote','--heads',REMOTE,BRANCH).split()
    if actual!=[head,BRANCH]:raise Refusal('Remote HEAD not verified; do not assume success')
    return dict(status='published',head=head,previous=peer,scan=scan)

def backup(repo,ssd=SSD_REPO,anchor=ANCHOR,physical=True):
    repo,head=check_repo(repo,anchor);clean(repo)
    if physical and not os.path.ismount(SSD_MOUNT):raise Refusal('Extreme SSD not physically mounted on M4')
    ssd=Path(ssd).absolute()
    if not ssd.is_dir() or ssd.is_symlink():raise Refusal('Existing SSD bare repository required')
    if val(ssd,'rev-parse','--is-bare-repository')!='true':raise Refusal('Not a bare backup repository')
    peer=val(ssd,'rev-parse',BRANCH)
    if peer==head:return dict(status='ssd_already_equal',head=head)
    # The caller must receive any missing remote commits first.
    if not ancestor(repo,anchor,peer) or not ancestor(repo,peer,head):
        raise Refusal('SSD branch not an ancestor; preserve and review both versions')
    git(repo,'push','--no-follow-tags',str(ssd),f'{head}:{BRANCH}',timeout=300)
    if val(ssd,'rev-parse',BRANCH)!=head:raise Refusal('SSD verification failed')
    return dict(status='ssd_verified',head=head,previous=peer)

def parse_probe(raw,device,head):
    dec=json.JSONDecoder(); s=raw.decode('utf-8'); pos=0; docs=[]
    while pos<len(s):
        while pos<len(s) and s[pos].isspace():pos+=1
        if pos==len(s):break
        doc,pos=dec.raw_decode(s,pos);docs.append(doc)
    if len(docs)!=2:raise Refusal('Expected preflight and environment objects')
    pre=docs[0]['preflight']; env=docs[1]['environment']
    if (pre.get('baseline_files')!=764 or pre.get('baseline_groups')!=14 or
        pre.get('patch_sha256_verified')!=3 or pre.get('stages')!={'R5':'applied','R6':'applied','R7':'applied'} or
        pre.get('pending')!=[] or pre.get('all_applied') is not True or pre.get('modified_pilot') is not False):
        raise Refusal('Pilot not the verified R7 state')
    if env.get('isolated_venv') is not True or env.get('native_platform') is not True:
        raise Refusal('Expected native isolated Apple Silicon Python')
    if set(env.get('modules',{}))!=set(DEPS):raise Refusal('Unexpected dependency set')
    modules={}
    for name in DEPS:
        m=env['modules'][name]
        if type(m.get('ok')) is not bool:raise Refusal('Invalid dependency result')
        version=m.get('version') if m['ok'] else None
        if m['ok'] and (not isinstance(version,str) or not re.fullmatch(r'[A-Za-z0-9._+!-]{1,60}',version)):
            raise Refusal('Invalid dependency version')
        modules[name]=dict(ok=m['ok'],version=version)
    python=env.get('python')
    if not isinstance(python,str) or not re.fullmatch(r'\d+\.\d+\.\d+',python):
        raise Refusal('Invalid Python version')
    for key in ('tesseract_executable_verified','swift_launcher_present','dependencies_ready'):
        if type(env.get(key)) is not bool:raise Refusal('Invalid executable probe')
    ready=all(x['ok'] for x in modules.values()) and env['tesseract_executable_verified']
    if ready!=env['dependencies_ready']:raise Refusal('Inconsistent dependency readiness')
    return dict(schema=SCHEMA,device=device,recorded_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        git_head_at_probe=head,pilot='V709_R7_verified',python=python,modules=modules,
        tesseract=env['tesseract_executable_verified'],swift_launcher=env['swift_launcher_present'],
        dependencies_ready=ready,native_vision_test='not_measured_by_probe',
        regression='not_measured_by_probe',field_accuracy='not_measured_by_probe')

def measure(repo,device,python,preflight,pilot,patches,anchor=ANCHOR):
    repo,head=check_repo(repo,anchor);clean(repo)
    if any(file_state(repo,n,h)!='verified' for n,h in PATCHES.items()):
        raise Refusal('Commit and verify missing CZ9 artifacts in shared Git first')
    if sys.platform!='darwin':raise Refusal('Physical macOS required; no Linux claim')
    brand=run(['/usr/sbin/sysctl','-n','machdep.cpu.brand_string']).stdout.decode().strip()
    if not re.match(r'^Apple '+device+r'(?:\s|$)',brand):raise Refusal('Device label does not match processor')
    p=Path(preflight)
    if not stat.S_ISREG(p.lstat().st_mode) or sha(p.read_bytes())!=PREFLIGHT_SHA:
        raise Refusal('Unverified R8 preflight script')
    r=run([python,'-I','-B',p,'--pilot',pilot,'--patches',patches,'--probe'],ok=(0,4))
    state=parse_probe(r.stdout,device,head)
    if (r.returncode==0)!=state['dependencies_ready']:raise Refusal('Dependency exit code mismatch')
    clean(repo)
    if val(repo,'rev-parse','HEAD')!=head:raise Refusal('HEAD changed during probe')
    return repo,state

def write_machine(repo,state):
    parent=Path(repo)/STATE
    if parent.exists() and (parent.is_symlink() or not parent.is_dir()):raise Refusal('Unsafe state directory')
    parent.mkdir(exist_ok=True)
    path=parent/(state['device']+'.json')
    if path.exists() and (path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode)):raise Refusal('Unsafe state file')
    if path.is_symlink():raise Refusal('Unsafe state symlink')
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=parent,prefix='.state-',delete=False) as f:
        name=f.name
        json.dump(state,f,indent=2,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(name,path)
    return path.relative_to(repo).as_posix()

def compare(repo,anchor=ANCHOR):
    repo,head=check_repo(repo,anchor)
    states={}
    for device in ('M1','M4'):
        r=git(repo,'show','HEAD:'+STATE+'/'+device+'.json',ok=(0,128))
        if r.returncode:states[device]={'status':'no_committed_probe'};continue
        s=json.loads(r.stdout)
        if s.get('schema')!=SCHEMA or s.get('device')!=device or set(s.get('modules',{}))!=set(DEPS):
            raise Refusal('Invalid committed machine state')
        at=s.get('git_head_at_probe')
        if not isinstance(at,str) or not re.fullmatch(r'[0-9a-f]{40}',at) or not ancestor(repo,at,head):
            raise Refusal('Machine report not in current history')
        missing=[x for x in DEPS if not s['modules'][x].get('ok')]
        if not s.get('tesseract'):missing.append('Tesseract')
        changed=bool(git(repo,'diff','--name-only',at,head,'--','.',':(exclude)'+STATE+'/**').stdout)
        states[device]=dict(status='last_committed_probe_only',recorded_utc=s['recorded_utc'],
             git_head_at_probe=at,other_tracked_changes_since_probe=changed,python=s['python'],missing=missing,swift_launcher=s['swift_launcher'],
             native_vision_test=s['native_vision_test'],regression=s['regression'],
             field_accuracy=s['field_accuracy'])
    return dict(head=head,machines=states,live_state_verified=False)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,default=REPO)
    sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('audit');a.add_argument('--device',choices=('M1','M4'),required=True)
    sub.add_parser('history-audit')
    sub.add_parser('compare')
    for name in ('receive','publish'):
        x=sub.add_parser(name);x.add_argument('--approved-remote',action='store_true',required=True)
    sub.add_parser('backup-m4')
    r=sub.add_parser('record');r.add_argument('--device',choices=('M1','M4'),required=True)
    for k in ('python','preflight','pilot','patches'):r.add_argument('--'+k,type=Path,required=True)
    sub.add_parser('self-test')
    a=p.parse_args(argv)
    try:
        if a.cmd=='self-test':
            return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SelfTest)).wasSuccessful() else 1
        if a.cmd=='audit': out=audit(a.repo,a.device)
        elif a.cmd=='history-audit':
            repo,head=check_repo(a.repo);out=scan_history(repo,head)
            out['external_upload_authorized']=False
        elif a.cmd=='compare':out=compare(a.repo)
        elif a.cmd=='receive':out=receive(a.repo)
        elif a.cmd=='publish':out=publish(a.repo)
        elif a.cmd=='backup-m4':out=backup(a.repo)
        elif a.cmd=='record':
            repo,state=measure(a.repo,a.device,a.python,a.preflight,a.pilot,a.patches)
            out=dict(state=state,changed_path=write_machine(repo,state),committed=False,
                     next='Review and commit only this file, then sync')
        print(json.dumps(out,indent=2,ensure_ascii=False));return 0
    except (Refusal,OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print('STOP: '+(str(e) if isinstance(e,Refusal) else type(e).__name__),file=sys.stderr)
        return 2

class SelfTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.a=self.root/'M4';self.b=self.root/'M1';self.peer=self.root/'peer.git';self.ssd=self.root/'ssd.git'
        self.a.mkdir();git(self.a,'init','-b','main')
        git(self.a,'config','user.name','Fixture');git(self.a,'config','user.email','fixture@example.invalid')
        self.commit(self.a,'base.py','x=1')
        self.anchor=val(self.a,'rev-parse','HEAD')
        run(['git','clone','--bare',self.a,self.peer])
        run(['git','clone','--bare',self.a,self.ssd])
        run(['git','clone',self.peer,self.b])
        # Do not assume origin is the synchronization destination.
        for r in (self.a,self.b):
            git(r,'remote','add',REMOTE,str(self.peer))
            git(r,'config','user.name','Fixture');git(r,'config','user.email','fixture@example.invalid')
    def commit(self,repo,name,value):
        f=repo/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(value)
        git(repo,'add','--',name);git(repo,'commit','-m','fixture')
        return val(repo,'rev-parse','HEAD')
    def test_roundtrip(self):
        x=self.commit(self.a,'update.py','x=2')
        self.assertEqual(publish(self.a,self.anchor)['head'],x)
        self.assertEqual(receive(self.b,self.anchor)['head'],x)
        y=self.commit(self.b,'m1.py','x=3')
        self.assertEqual(publish(self.b,self.anchor)['head'],y)
        self.assertEqual(receive(self.a,self.anchor)['head'],y)
        self.assertEqual(backup(self.a,self.ssd,self.anchor,False)['head'],y)
        self.assertEqual(val(self.ssd,'rev-parse',BRANCH),y)
        self.assertEqual(receive(self.a,self.anchor)['status'],'already_equal')
    def test_divergence(self):
        x=self.commit(self.a,'a.py','x=2');publish(self.a,self.anchor)
        y=self.commit(self.b,'b.py','x=3')
        for action in (receive,publish):
            with self.assertRaises(Refusal):action(self.b,self.anchor)
        self.assertEqual(val(self.b,'rev-parse','HEAD'),y)
        self.assertEqual(val(self.peer,'rev-parse',BRANCH),x)
    def test_dirty_and_wrong_history(self):
        (self.b/'untracked.py').write_text('x=2')
        with self.assertRaises(Refusal):receive(self.b,self.anchor)
        with self.assertRaises(Refusal):check_repo(self.b,'0'*40)
    def test_wrong_push_target(self):
        git(self.b,'remote','set-url','--push',REMOTE,str(self.ssd))
        with self.assertRaises(Refusal):publish(self.b,self.anchor)
    def test_local_ahead(self):
        x=self.commit(self.b,'local.py','x=2')
        self.assertEqual(receive(self.b,self.anchor)['status'],'local_ahead_publish_needed')
        self.assertEqual(val(self.b,'rev-parse','HEAD'),x)
    def test_history_guard(self):
        self.commit(self.a,'credentials.json','fixture')
        self.assertGreater(scan_history(self.a,val(self.a,'rev-parse','HEAD'),self.anchor)['risk_path_count'],0)
        with self.assertRaises(Refusal):publish(self.a,self.anchor)
        self.assertEqual(val(self.peer,'rev-parse',BRANCH),self.anchor)
    def test_large_blob_guard(self):
        self.commit(self.a,'big.txt','x'*(MAX_NEW_BLOB+1))
        with self.assertRaises(Refusal):publish(self.a,self.anchor)
    def test_probe_parser_and_machine_comparison(self):
        pre=dict(baseline_files=764,baseline_groups=14,patch_sha256_verified=3,
                 stages=dict(R5='applied',R6='applied',R7='applied'),pending=[],all_applied=True,modified_pilot=False)
        env=dict(python='3.13.17',native_platform=True,isolated_venv=True,
                 modules={k:dict(ok=True,version='1.0') for k in DEPS},
                 tesseract_executable_verified=False,swift_launcher_present=True,dependencies_ready=False)
        raw=(json.dumps({'preflight':pre})+json.dumps({'environment':env})).encode()
        s=parse_probe(raw,'M1',self.anchor)
        self.assertFalse(s['dependencies_ready']);self.assertNotIn('environment',s)
        rel=write_machine(self.b,s)
        git(self.b,'add','--',rel);git(self.b,'commit','-m','machine fixture')
        publish(self.b,self.anchor);receive(self.a,self.anchor)
        c=compare(self.a,self.anchor)
        self.assertEqual(c['machines']['M1']['missing'],['Tesseract'])
        self.assertEqual(c['machines']['M4']['status'],'no_committed_probe')
        env['dependencies_ready']=True
        with self.assertRaises(Refusal):parse_probe((json.dumps({'preflight':pre})+json.dumps({'environment':env})).encode(),'M1',self.anchor)
    def test_unrelated_remote(self):
        other=self.root/'other';other.mkdir();git(other,'init','-b','main')
        git(other,'config','user.name','Fixture');git(other,'config','user.email','fixture@example.invalid')
        self.commit(other,'unrelated.py','x=9')
        git(self.b,'remote','set-url',REMOTE,str(other))
        with self.assertRaises(Refusal):receive(self.b,self.anchor)
        self.assertEqual(val(self.b,'rev-parse','HEAD'),self.anchor)

    def test_history_guard_deleted_later(self):
        self.commit(self.a,'private.key','fake')
        git(self.a,'rm','private.key');git(self.a,'commit','-m','fixture delete')
        with self.assertRaises(Refusal):publish(self.a,self.anchor)

    def test_machine_path_symlink(self):
        (self.b/STATE).symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(Refusal):write_machine(self.b,dict(device='M1'))

    def test_ssd_divergence(self):
        x=self.commit(self.a,'a.py','x=2');backup(self.a,self.ssd,self.anchor,False)
        self.commit(self.b,'b.py','x=3')
        with self.assertRaises(Refusal):backup(self.b,self.ssd,self.anchor,False)
        self.assertEqual(val(self.ssd,'rev-parse',BRANCH),x)

if __name__=='__main__':raise SystemExit(main())
