"""V395-399: imported Apple Vision evidence, conservative review-only casting clues."""
import argparse,json,re
from collections import defaultdict
from pathlib import Path
from .rank import Catalog, identity_tokens, GENERIC
from .recognition_v374 import signature
from .evidence import FLAGS
from .workflow import digest
from .transfer import encoded,write_new

PROFILES=('gray','invert','sharp','threshold')
PREFERRED=PROFILES[:3]
FILE=re.compile(r'crop(\d{2})_(gray|invert|sharp|threshold)\.png\Z')

# V395: bind filenames to the archived input manifest; the imported Apple report
# itself contains no image hashes or coordinates, so origin remains a claim.
def import_reads(raw, frozen, image_dir):
    if frozen.get('schema')!='jarvis-collection-ocr-v314':raise ValueError('Wrong frozen input')
    expected={}
    for r in frozen['reads']:
        name=r['id']+'.png'; m=FILE.fullmatch(name)
        if not m:continue
        if name in expected or r['profile']!=m[2] or digest((Path(image_dir)/name).read_bytes())!=r['image_sha256']:raise ValueError('Archived image mismatch')
        expected[name]=r
    groups=defaultdict(dict)
    if not isinstance(raw,list) or len(raw)!=len(expected) or not expected or len(raw)>400:raise ValueError('Incomplete batch')
    seen=set()
    for r in raw:
        if not isinstance(r,dict) or set(r)!={'file','lines'} or not isinstance(r['file'],str) or r['file'] not in expected or r['file'] in seen:raise ValueError('Invalid or duplicate input')
        seen.add(r['file']);m=FILE.fullmatch(r['file']);lines=r['lines']
        if not isinstance(lines,list) or len(lines)>100:raise ValueError('Invalid lines')
        for l in lines:
            if not isinstance(l,dict) or set(l)!={'text','confidence'} or not isinstance(l['text'],str) or not 1<=len(l['text'])<=1000 or type(l['confidence']) not in (int,float) or not 0<=l['confidence']<=1:raise ValueError('Invalid line')
        groups[int(m[1])][m[2]]=dict(file=r['file'],lines=lines,expected_image_sha256=expected[r['file']]['image_sha256'],source_sha256=expected[r['file']]['source_sha256'],crop_box=expected[r['file']]['box'])
    for g in groups.values():
        if set(g)!=set(PROFILES) or len({(r['source_sha256'],tuple(r['crop_box'])) for r in g.values()})!=1:raise ValueError('Mixed crop or missing profile')
    return dict(groups)

# V396/397: complete lines, literal token boundaries, exact full year first.
# Approximate candidates have at most one character edit, never a preferred name.
def one_edit(a,b):
    if a==b or abs(len(a)-len(b))>1:return False
    if len(a)==len(b):return sum(x!=y for x,y in zip(a,b))==1
    if len(a)>len(b):a,b=b,a
    i=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),len(a))
    return a[i:]==b[i+1:]

def full_year(t):return t[0] if t and re.fullmatch(r'(19|20)\d{2}',t[0]) else None
class Index:
    def __init__(self,catalog):
        self.exact=defaultdict(dict);self.years=defaultdict(dict);self.by_length=defaultdict(list)
        for item in catalog.names.values():
            for name in sorted({r['name'] for r in item['eligible']+item['excluded']}):
                t=tuple(identity_tokens(name))
                if not t or ' '.join(t) in GENERIC:continue
                entry=dict(name=name,eligible=bool(item['eligible']),excluded=bool(item['excluded']))
                self.exact[t][name]=entry;self.years[signature(name)][name]=entry
                if len(t)>=2:self.by_length[len(t)].append((t,entry))
    def match(self,text):
        t=tuple(identity_tokens(text.replace('™','').replace('®','')))
        if not t or len(t)>14 or ' '.join(t) in GENERIC:return []
        direct=self.exact.get(t,{})
        if direct:return [(e,'literal') for e in direct.values()]
        aliases=[e for e in self.years.get(signature(text),{}).values() if not (full_year(t) and full_year(identity_tokens(e['name'])) and full_year(t)!=full_year(identity_tokens(e['name'])))]
        if aliases:return [(e,'year_alias') for e in aliases]
        out=[]
        for cand,e in self.by_length[len(t)]:
            diff=[(a,b) for a,b in zip(t,cand) if a!=b]
            if len(diff)!=1 or not any(a==b and len(a)>=3 and a.isalpha() for a,b in zip(t,cand)):continue
            a,b=diff[0]
            if (t[0]==a and (a.isdigit() or b.isdigit())) :continue
            if min(len(a),len(b))>=2 and one_edit(a,b):out.append((e,'one_edit'))
            elif a==t[-1] and b==cand[-1] and len(t)>=4 and len(a)>=1 and len(b)-len(a)<=2 and b.startswith(a) and full_year(t)==full_year(cand) and full_year(t):out.append((e,'suffix_incomplete'))
        return out

# V398: corroboration is correlated evidence, not confidence multiplication.
# Threshold is retained for audit only; no auto confirmation or price approval.
def review(index,group):
    hits={}
    for profile in PROFILES:
        for line in group[profile]['lines']:
            if line['confidence']<.5:continue
            for e,kind in index.match(line['text']):
                h=hits.setdefault(e['name'],dict(**e,evidence=[]))
                h['evidence'].append(dict(profile=profile,kind=kind,text=line['text'],ocr_confidence=line['confidence']))
    for h in hits.values():
        h['exact_profiles']=sorted({e['profile'] for e in h['evidence'] if e['profile'] in PREFERRED and e['kind'] in ('literal','year_alias')})
        h['literal_profiles']=sorted({e['profile'] for e in h['evidence'] if e['profile'] in PREFERRED and e['kind']=='literal'})
        h['approx_profiles']=sorted({e['profile'] for e in h['evidence'] if e['profile'] in PREFERRED and e['kind'] in ('one_edit','suffix_incomplete')})
    candidates=sorted((h for h in hits.values() if h['exact_profiles'] or h['approx_profiles']),key=lambda h:(-len(h['exact_profiles']),-len(h['literal_profiles']),-len(h['approx_profiles']),h['name']))
    exact=[h for h in candidates if h['exact_profiles']];blocks=[];top=None
    if not exact:blocks.append('no_exact_name')
    elif len(exact)!=1:blocks.append('conflicting_exact_names')
    elif len(exact[0]['exact_profiles'])<2:
        h=exact[0]
        # A literal exact read plus two corroborating near reads can prioritize a
        # unique review hint, never if digits explicitly disagree.
        good=set()
        target=tuple(identity_tokens(h['name']))
        for e in h['evidence']:
            if e['kind']!='one_edit' or e['profile'] not in PREFERRED:continue
            observed=tuple(identity_tokens(e['text']))
            if len(observed)==len(target) and all(not (a.isdigit() and b.isdigit() and a!=b) and not (re.findall(r'\d',a) and re.findall(r'\d',b) and re.findall(r'\d',a)!=re.findall(r'\d',b)) for a,b in zip(observed,target)):
                good.add(e['profile'])
        if len(h['literal_profiles'])!=1 or len(good-set(h['exact_profiles']))<2 or len(candidates)!=1:blocks.append('single_exact_profile')
    if any(h['excluded'] or not h['eligible'] for h in exact):blocks.append('scope_unresolved')
    # Near matches are review hints, never override an exact clue or resolve its scope.
    if not blocks:top=exact[0]['name']
    return dict(preferred_review_name=top,candidates=candidates,blocks=blocks,reads=group,independent_reads=False,confirmed=False,**FLAGS)

# V399: labels used only after prediction; no independent holdout claim.
def replay(raw,frozen,image_dir,catalog_path):
    if frozen.get('catalog_sha256')!=digest(Path(catalog_path).read_bytes()):raise ValueError('Catalog mismatch')
    groups=import_reads(raw,frozen,image_dir);index=Index(Catalog(catalog_path))
    rows=[dict(index=i,**review(index,g)) for i,g in sorted(groups.items())]
    labels={r['index']:r['reference'] for r in frozen['manual']}
    if set(labels)!=set(groups) or len(labels)!=len(frozen['manual']):raise ValueError('Label mismatch')
    for r in rows:
        expected=signature(labels[r['index']]);r['reference']=labels[r['index']]
        r['correct']=bool(r['preferred_review_name'] and signature(r['preferred_review_name'])==expected)
        r['candidate_found']=any(signature(h['name'])==expected for h in r['candidates'])
    metrics=dict(crops=len(rows),top1=sum(r['correct'] for r in rows),wrong_top1=sum(bool(r['preferred_review_name']) and not r['correct'] for r in rows),abstained=sum(not r['preferred_review_name'] for r in rows),candidate_found=sum(r['candidate_found'] for r in rows))
    return dict(schema='jarvis-apple-review-v399',metrics=metrics,rows=rows,apple_report_sha256=digest(encoded(raw)),frozen_report_sha256=digest(encoded(frozen)),remote_image_hash_verified=False,independent_holdout=False,new_ocr_run=False,confirmed=False,**FLAGS)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('apple','frozen','images','catalog','out'):p.add_argument(name)
    a=p.parse_args();r=replay(json.loads(Path(a.apple).read_text()),json.loads(Path(a.frozen).read_text()),a.images,a.catalog);write_new(a.out,r);print(json.dumps(r['metrics']))
if __name__=='__main__':main()
