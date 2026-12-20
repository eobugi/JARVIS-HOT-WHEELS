"""Check original ChatZippy TXT/Markdown bytes and user-supplied boundary anchors.
No content printed; structure is heuristic, not proof of server completeness.
"""
import hashlib,re
from pathlib import Path

def audit(raw,*,title,first,last):
    if type(raw) is not bytes or not 0<len(raw)<=100*1024*1024:raise ValueError('Invalid export size')
    if any(not isinstance(x,str) or not x.strip() for x in (title,first,last)):raise ValueError('Explicit anchors required')
    text=raw.decode('utf-8-sig').replace('\r\n','\n');lines=text.splitlines()
    roles=[];fence=None
    for i,line in enumerate(lines):
        m=re.match(r'^\s{0,3}(`{3,}|~{3,})',line)
        if m:
            token=m.group(1)
            if fence is None:fence=token
            elif token[0]==fence[0] and len(token)>=len(fence) and not line.strip()[len(token):].strip():fence=None
            continue
        if fence is None and line.strip() in ('## You','## ChatGPT'):roles.append((i,line.strip()))
    contents=['\n'.join(lines[pos+1:roles[j+1][0] if j+1<len(roles) else len(lines)]).strip() for j,(pos,_) in enumerate(roles)]
    first_ok=bool(roles and roles[0][1]=='## You' and contents[0].startswith(first.strip()))
    last_ok=bool(roles and contents[-1].endswith(last.strip()))
    both={r for _,r in roles}=={'## You','## ChatGPT'}
    alternating=all(roles[i][1]!=roles[i-1][1] for i in range(1,len(roles)))
    title_ok=bool(lines and lines[0].strip()=='# '+title.strip())
    return dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),user_messages=sum(r=='## You' for _,r in roles),assistant_messages=sum(r=='## ChatGPT' for _,r in roles),title_ok=title_ok,first_ok=first_ok,last_ok=last_ok,structural_match=bool(title_ok and first_ok and last_ok and both and alternating and all(contents) and fence is None),server_completeness_verified=False,original_required=True)

def audit_file(path,**anchors):
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.suffix.lower() not in ('.md','.txt') or p.stat().st_size>100*1024*1024:raise ValueError('Original TXT/MD required')
    return audit(p.read_bytes(),**anchors)
