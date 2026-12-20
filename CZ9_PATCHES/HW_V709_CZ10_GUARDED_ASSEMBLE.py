#!/usr/bin/env python3
"""M4-only protected V709 R7 pilot assembler. No production, network, install or Git write.
Uses existing hash-pinned Guard, assembler and preflight, without changing old tools.
Run with python3 -I -B. --check is read-only; --assemble creates one new pilot.
"""
import argparse
import base64
import collections
import hashlib
import json
import os
import re
import stat
import sys
import types
import unicodedata
import zipfile
from pathlib import Path

PROJECT = 'hot-wheels'
HEAD = '12a1fd856e511bc521de394c4232286a294d476e'
PILOT = 'PILOT_CZ9_V709_GUARDED_R7'
ASSEMBLER = 'HW_V709_CZ9_ASSEMBLE.py'
PREFLIGHT = 'HW_V709_CZ9_PREFLIGHT.py'
GUARD = 'JOANNA_GUARD.py'
ANCHORS = {
    GUARD: '8223d8803ec731b9acdc5b7fb7eebeada648234c280cd979b7fa5336eb92d5c8',
    ASSEMBLER: 'd0f1450e70b4e3a69305d5e5af815d73fb73588c363d5b031c5a5037d1cd6144',
    PREFLIGHT: '76d9247a1f86c38db09c502b5e2c41a965309284579a5fbb0c9bf19a8d6778fc',
}
MAX_PLAN = 128 * 1024**2
MAX_FILES = 2000
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW

class Refusal(Exception):
    pass

def need(ok, message):
    if not ok:
        raise Refusal(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def plain_path(p):
    p = Path(p)
    need(p.is_absolute() and '..' not in p.parts, 'Invalid absolute path')
    for q in reversed((p, *p.parents)):
        need(not q.is_symlink(), 'Symlink: ' + str(q))
    return p

def read_plain(p, maximum=MAX_PLAN):
    p = plain_path(p)
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        s = os.fstat(f.fileno())
        need(stat.S_ISREG(s.st_mode) and s.st_size <= maximum, 'Invalid source file: ' + str(p))
        raw = f.read(maximum + 1)
    need(len(raw) == s.st_size and len(raw) <= maximum, 'Source changed or too large: ' + str(p))
    return raw

def pinned_module(p, name):
    raw = read_plain(p, 1_000_000)
    need(sha(raw) == ANCHORS[name], 'Tool SHA256 mismatch: ' + name)
    mod = types.ModuleType('_guarded_' + name.removesuffix('.py'))
    mod.__file__ = str(p)
    exec(compile(raw, str(p), 'exec'), mod.__dict__)
    return mod

def paths(guard, head):
    guard.physical()
    need(guard.device == 'M4', 'M4 only; do not run on M1/iPhone')
    guard.require_ssd()
    local, ssd, repo_name = guard.roots(PROJECT)
    patches = local / repo_name / 'CZ9_PATCHES'
    # Read-only Git gate. No commit/push or repo initialization.
    guard.code_path(patches / ASSEMBLER, PROJECT, head)
    root = guard.data_root(PROJECT)
    plain_path(root)
    need(root.is_dir(), 'Missing existing JOANNA_GUARDED directory')
    target = guard.destination(root / PILOT, PROJECT, 'data', head)
    need(not os.path.lexists(target), 'Pilot already exists; no second copy or overwrite: ' + str(target))
    guard.space(target, 0)
    return local, ssd, patches, root, target

def relative(rel):
    need(isinstance(rel, str) and rel and not rel.startswith('/') and '\\' not in rel,
         'Invalid relative destination')
    parts = rel.split('/')
    need(all(p and p not in ('.','..') and not p.startswith('.') and '\x00' not in p for p in parts),
         'Unsafe relative destination: ' + rel)
    return parts

def folded(path):
    return unicodedata.normalize('NFD', path).casefold()

class Plan:
    def __init__(self):
        self.files = {}
        self.names = {}
        self.dirs = set()
        self.bytes = 0

    def add(self, rel, raw, allow_identical=False):
        parts = relative(rel)
        for i in range(1, len(parts)+1):
            name = '/'.join(parts[:i]); key = folded(name)
            need(key not in self.names or self.names[key] == name, 'Case/Unicode collision: ' + rel)
            self.names[key] = name
            if i < len(parts):
                need(name not in self.files, 'File/directory collision: ' + rel)
                self.dirs.add(name)
        need(rel not in self.dirs, 'Directory/file collision: ' + rel)
        if rel in self.files:
            need(allow_identical and self.files[rel] == raw, 'Unexpected file collision: ' + rel)
            return
        self.bytes += len(raw)
        need(self.bytes <= MAX_PLAN and len(self.files) < MAX_FILES, 'Assembly plan exceeds bounded size')
        self.files[rel] = raw

    def prefix(self, z, prefix, dest=''):
        for entry in z.infolist():
            if not entry.is_dir() and entry.filename.startswith(prefix):
                rel = entry.filename[len(prefix):]
                if rel:
                    self.add(dest + rel, z.read(entry), allow_identical=True)

def additions(raw):
    """Strict Git unified diff subset: new regular files, single all-add hunk.
    No subprocess writes, overwrite, modes, binary patches or deletions.
    """
    # R1-R4 are pinned git format-patch emails; R5-R7 are raw diffs.
    # Accept only the known envelope shape and the exact conventional trailer.
    if raw.startswith(b'From '):
        start = raw.find(b'\ndiff --git ')
        need(start > 0 and b'\n---\n' in raw[:start] and raw.endswith(b'\n-- \n2.56.1\n\n'),
             'Invalid format-patch envelope')
        raw = raw[start+1:-len(b'-- \n2.56.1\n\n')]
    lines = raw.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        m = re.fullmatch(rb'diff --git a/([A-Za-z0-9_./-]+) b/\1\n', lines[i]); i += 1
        need(m is not None, 'Unsupported patch path/header')
        path = m.group(1).decode('ascii'); relative(path)
        need(i+5 <= len(lines) and lines[i] == b'new file mode 100644\n', 'Only new regular files allowed'); i += 1
        index = re.fullmatch(rb'index 0{7,40}\.\.([0-9a-f]{7,40})\n', lines[i]); i += 1
        need(index is not None, 'Invalid new-file Git index')
        need(lines[i] == b'--- /dev/null\n' and lines[i+1] == b'+++ b/' + m.group(1) + b'\n', 'Invalid patch destination'); i += 2
        hunk = re.fullmatch(rb'@@ -0,0 \+1(?:,([0-9]+))? @@\n', lines[i]); i += 1
        need(hunk is not None, 'Unsupported patch hunk')
        count = int(hunk.group(1) or b'1'); need(count > 0 and i+count <= len(lines), 'Invalid patch line count')
        chunk = lines[i:i+count]; i += count
        need(all(s.startswith(b'+') for s in chunk), 'Patch has non-addition lines')
        content = b''.join(s[1:] for s in chunk)
        if i < len(lines) and lines[i] == b'\\ No newline at end of file\n':
            need(content.endswith(b'\n'), 'Invalid no-newline marker'); content = content[:-1]; i += 1
        blob = hashlib.sha1(b'blob ' + str(len(content)).encode() + b'\x00' + content).hexdigest()
        need(blob.startswith(index.group(1).decode()), 'Git blob mismatch: ' + path)
        yield path, content

def source(guard, p, expected):
    p = guard.source(p, PROJECT)
    raw = read_plain(p)
    need(sha(raw) == expected, 'SHA256 mismatch: ' + str(p))
    return raw

def recover_v304(guard, old, downloads, local, ssd):
    # Reuse original targeted discovery; read guard-approved regular files only.
    candidates = list(old.candidate_paths(downloads, local, ssd))
    for p in candidates:
        if p.name != old.V304:
            continue
        p = guard.source(p, PROJECT)
        raw = read_plain(p)
        if sha(raw) == old.HASH[old.V304]:
            return raw, str(p)
    for p in candidates:
        if p.name == old.V304:
            continue
        p = guard.source(p, PROJECT)
        try:
            with os.fdopen(os.open(plain_path(p), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
                need(stat.S_ISREG(os.fstat(f.fileno()).st_mode), 'Nonregular archive')
                with zipfile.ZipFile(f) as z:
                    found = old.try_parent(z, 2, str(p))
                    if found:
                        return found
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as err:
            print('Skipped targeted archive:', p, type(err).__name__, flush=True)
    raise Refusal('BRAK DOSTEPU: ' + old.V304 + '; no pilot created')

def build_plan(guard, old, pre, local, ssd, patches):
    plan = Plan()
    with old.valid_zip(source(guard, local/old.BASE, old.HASH[old.BASE]), old.BASE, 813) as base:
        plan.prefix(base, 'BAZA_V654/')
        for prefix in ('DOWODY_M1_V424/', 'ZDJECIE_TESTOWE/'):
            plan.prefix(base, prefix, prefix)
    with old.valid_zip(source(guard, local/old.OVERLAY, old.HASH[old.OVERLAY]), old.OVERLAY, 12) as overlay:
        plan.prefix(overlay, 'NAKLADKA/')
    v304, origin = recover_v304(guard, old, guard.downloads, local, ssd)
    old.valid_zip(v304, old.V304, 65).close()
    plan.add('PRZEKAZANIE_HW4_R3/TEST_KOLEKCJI/' + old.V304, v304)
    plan.add(old.APP + '/checkpoints/v370_374/' + old.PROTOCOL,
             old.anchor(base64.b64decode(old.PROTOCOL_B64, validate=True), old.PROTOCOL))
    common = local/'PILOT_V709_FIX.pf89hl'
    for name in old.COMMONS:
        sub = 'tests' if name.startswith('test_') else 'jarvis_hw'
        plan.add('/'.join((old.APP, sub, name)), source(guard, common/'NAKLADKA'/old.APP/sub/name, old.HASH[name]), allow_identical=True)
    plan.add('catalog_index.json', source(guard, common/'catalog_index.json', old.HASH['catalog_index.json']))
    for name in old.PATCHES:
        for rel, data in additions(source(guard, patches/name, old.HASH[name])):
            plan.add(old.APP + '/' + rel, data)
    for name in ('photo_retry_v709.py','photo_visual_v709.py','photo_body_v709.py','reference_curation_v709.py'):
        need(sha(plan.files[old.APP+'/jarvis_hw/'+name]) == old.HASH[name], 'R1-R4 postimage mismatch: ' + name)
    for stage, name, expected, postimages in pre.DELTAS:
        changed = dict(additions(source(guard, patches/name, expected)))
        need({k:sha(v) for k,v in changed.items()} == postimages, 'R5-R7 postimage mismatch: ' + stage)
        for rel, data in changed.items():
            plan.add(old.APP + '/' + rel, data)
    validate_plan(plan, pre)
    marker = pre.MARKER_PREFIX + b'JOANNA GUARD CZ10; R7 verified; no OCR or regression yet.\n'
    marker += ('V304: ' + origin + '\n').encode()
    return plan, marker

def validate_plan(plan, pre):
    special = {pre.APP+'/'+rel: value for _,_,_,files in pre.DELTAS for rel,value in files.items()}
    groups = collections.defaultdict(list)
    seen = {}
    for rel, raw in plan.files.items():
        h = sha(raw)
        if rel in special:
            seen[rel] = h
        else:
            parts = rel.split('/')
            group = '/'.join(parts[:2]) if parts[0] == pre.APP else parts[0]
            groups[group].append([rel,h])
    need(seen == special, 'R5-R7 complete postimages mismatch')
    need({k:pre.group_digest(v) for k,v in groups.items()} == pre.BASE, 'R4 complete baseline mismatch')
    need(len(plan.files) == sum(n for n,_ in pre.BASE.values()) + len(special), 'Unexpected file count')

def open_absolute_dir(p):
    # Anchor every directory via openat, without symlink traversal.
    p = plain_path(p)
    fd = os.open('/', DIR_FLAGS)
    try:
        for name in p.parts[1:]:
            nxt = os.open(name, DIR_FLAGS, dir_fd=fd)
            os.close(fd); fd = nxt
        return fd
    except BaseException:
        os.close(fd)
        raise

class ProtectedOutput:
    """Guard policy gates plus descriptor-relative exclusive creation on the SSD.
    No path-based write after anchor. Failed output is retained, no automatic retry.
    """
    def __init__(self, guard, root, target, head, reserve):
        self.guard, self.root, self.target, self.head, self.reserve = guard, root, target, head, reserve
        self.mountfd = self.rootfd = self.pilotfd = None

    def __enter__(self):
        self.guard.physical()
        need(self.guard.device == 'M4', 'M4 only')
        self.guard.require_ssd()
        need(self.root == self.guard.data_root(PROJECT) and self.target == self.root/PILOT, 'Wrong protected root or pilot name')
        self.guard.space(self.target, 0)
        self.mountfd = open_absolute_dir(self.guard.mount)
        try:
            self.dev = os.fstat(self.mountfd).st_dev
            self.rootfd = open_absolute_dir(self.root)
            self.live()
            self.guard.destination(self.target, PROJECT, 'data', self.head)
            v = os.fstatvfs(self.rootfd)
            need(v.f_bavail*v.f_frsize >= self.reserve, 'SSD reserve too small')
            os.mkdir(self.target.name, 0o700, dir_fd=self.rootfd)
            self.pilotfd = os.open(self.target.name, DIR_FLAGS, dir_fd=self.rootfd)
            self.live()
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def __exit__(self,*args):
        for fd in (self.pilotfd,self.rootfd,self.mountfd):
            if fd is not None:
                os.close(fd)

    def live(self):
        self.guard.require_ssd()
        need(os.stat(self.guard.mount).st_dev == self.dev, 'SSD device changed')
        need(os.fstat(self.rootfd).st_dev == self.dev, 'Guarded root outside SSD')
        current = open_absolute_dir(self.root)
        try:
            a,b = os.fstat(current),os.fstat(self.rootfd)
            need((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino), 'Guarded root replaced')
        finally:
            os.close(current)
        if self.pilotfd is not None:
            current = os.stat(self.target.name, dir_fd=self.rootfd, follow_symlinks=False)
            bound = os.fstat(self.pilotfd)
            need(stat.S_ISDIR(current.st_mode) and (current.st_dev,current.st_ino)==(bound.st_dev,bound.st_ino) and bound.st_dev==self.dev, 'Pilot moved/replaced')

    def put(self, rel, raw):
        self.live()
        dest = self.guard.destination(self.target/rel, PROJECT, 'data', self.head)
        self.guard.space(dest, len(raw))
        parts = relative(rel)
        fd = os.dup(self.pilotfd)
        try:
            for name in parts[:-1]:
                self.live()
                try:
                    os.mkdir(name, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                nxt = os.open(name, DIR_FLAGS, dir_fd=fd)
                os.close(fd); fd = nxt
                need(os.fstat(fd).st_dev == self.dev, 'Subdirectory outside verified SSD')
            self.live()
            self.guard.space(dest, len(raw))
            v = os.fstatvfs(fd)
            need(v.f_bavail*v.f_frsize >= self.reserve + len(raw), 'SSD reserve after write too small')
            with os.fdopen(os.open(parts[-1], FILE_FLAGS, 0o600, dir_fd=fd), 'wb') as out:
                need(os.fstat(out.fileno()).st_dev == self.dev, 'File outside verified SSD')
                out.write(raw); out.flush(); os.fsync(out.fileno())
            self.live()
        finally:
            os.close(fd)

    def verify(self, expected):
        self.live()
        actual = {}
        def visit(fd,prefix=''):
            for name in os.listdir(fd):
                rel = prefix+name
                s = os.stat(name,dir_fd=fd,follow_symlinks=False)
                need(s.st_dev==self.dev, 'Foreign volume in pilot')
                if stat.S_ISDIR(s.st_mode):
                    need(any(k.startswith(rel+'/') for k in expected), 'Unexpected directory: '+rel)
                    sub = os.open(name,DIR_FLAGS,dir_fd=fd)
                    try: visit(sub,rel+'/')
                    finally: os.close(sub)
                else:
                    need(stat.S_ISREG(s.st_mode) and rel in expected, 'Unexpected file: '+rel)
                    with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
                        need(stat.S_ISREG(os.fstat(f.fileno()).st_mode),'Nonregular output')
                        h=hashlib.sha256()
                        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
                    actual[rel]=h.hexdigest()
        visit(self.pilotfd)
        need(actual==expected, 'Full disk readback mismatch')
        self.live()

def run(guard, gm, head, write):
    local, ssd, patches, root, target = paths(guard, head)
    old = pinned_module(patches/ASSEMBLER, ASSEMBLER)
    pre = pinned_module(patches/PREFLIGHT, PREFLIGHT)
    plan, marker = build_plan(guard, old, pre, local, ssd, patches)
    for rel in (*plan.files, pre.MARKER):
        guard.destination(target/rel, PROJECT, 'data', head)
    # Reserve data bytes plus conservative filesystem overhead (1 MiB per file).
    budget = plan.bytes+len(marker)+(len(plan.files)+1)*1024**2
    guard.space(target, budget)
    result = dict(status='ready_read_only', device='M4', head=head, destination=str(target),
                  files=len(plan.files), bytes=plan.bytes, reserve_bytes=gm.RESERVE_SSD,
                  space_budget_bytes=budget, baseline_groups=len(pre.BASE), r7='planned_verified',
                  native_vision_tested=False, full_regression_tested=False, production_modified=False)
    if not write:
        return result
    paths(guard,head)
    guard.space(target,budget)
    hashes = {k:sha(v) for k,v in plan.files.items()}
    with ProtectedOutput(guard, root, target, head, gm.RESERVE_SSD) as output:
        for rel, data in plan.files.items():
            output.put(rel,data)
        output.verify(hashes)
        guard.code_path(patches/ASSEMBLER,PROJECT,head)
        output.put(pre.MARKER,marker)
        output.verify({**hashes,pre.MARKER:sha(marker)})
    inspected = pre.inspect(target,patches)
    need(inspected['all_applied'], 'R7 preflight not fully applied')
    result.update(status='assembled_verified',r7='applied',readback_files=len(hashes),preflight=inspected)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--assemble',action='store_true')
    args=p.parse_args()
    try:
        need(sys.flags.isolated and sys.dont_write_bytecode,'Use python3 -I -B')
        home=Path.home(); mount=Path('/Volumes/Extreme SSD')
        # Reject non-M4 before loading any external tool.
        import platform
        need(platform.system()=='Darwin' and platform.machine()=='arm64','M4 macOS only')
        gm=pinned_module(mount/'JOANNA/ARCHIWA WSPÓLNE/NARZEDZIA'/GUARD,GUARD)
        guard=gm.Guard()
        print(json.dumps(run(guard,gm,HEAD,args.assemble),indent=2,ensure_ascii=False),flush=True)
        return 0
    except Exception as e:
        print('STOP:',type(e).__name__,str(e),file=sys.stderr,flush=True)
        print('No automatic deletion, overwrite or retry. If assembly began, inspect incomplete pilot.',file=sys.stderr,flush=True)
        return 2

if __name__ == '__main__':
    sys.exit(main())
