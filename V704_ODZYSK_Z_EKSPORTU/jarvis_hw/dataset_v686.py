"""Validate declared source inventories and describe differences, offline."""
import hashlib,json
from .dataset_v670 import _hash

ENV=('python','pillow','system','machine','implementation')


def inventory(runtime):
    rows=runtime['files']
    if not isinstance(rows,list) or not 1<=len(rows)<=2000 or type(runtime['source_files']) is not int or runtime['source_files']!=len(rows):
        raise ValueError('source inventory count')
    names=[]; total=0
    for r in rows:
        name=r['name']; size=r['bytes']
        if set(r)!={'name','sha256','bytes'} or not isinstance(name,str) or not name.endswith('.py') or len(name)<=3 or '/' in name or '\\' in name or any(ord(c)<32 for c in name) or not _hash(r['sha256']) or type(size) is not int or not 0<=size<=2_000_000:
            raise ValueError('invalid source inventory entry')
        names.append(name); total+=size
    if total>20_000_000 or names!=sorted(set(names)):
        raise ValueError('source inventory ordering or size')
    digest=hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
    if digest!=runtime['source_sha256'] or runtime['authenticated'] is not False or any(not isinstance(runtime[k],str) or not runtime[k] for k in ENV):
        raise ValueError('source inventory fingerprint or environment')
    return {r['name']:r for r in rows}


def differences(before,after):
    a,b=inventory(before),inventory(after)
    return dict(added=sorted(b.keys()-a.keys()),removed=sorted(a.keys()-b.keys()),changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),environment={k:dict(before=before[k],after=after[k]) for k in ENV if before[k]!=after[k]},authenticated=False,source_files_reopened=False)
