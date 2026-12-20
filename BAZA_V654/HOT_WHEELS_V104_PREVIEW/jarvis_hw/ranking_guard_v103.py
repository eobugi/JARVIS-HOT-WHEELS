"""Experimental offline reranking of verified retry evidence, no automatic approval.
Raw scores and scope are retained. The review order is a heuristic, not confidence.
"""
import argparse, copy, json, re, tempfile
from pathlib import Path
from . import retry_compare_v55, label_reference
from .rank import key, tokens, Catalog
from .workflow import read_saved, read_input, digest, review_html
from .evidence import FLAGS

MAX_GAP=.03

def original_ids(row):
    return {o['id'] for o in row['observations'] if re.fullmatch(r'O\d+',o['id']) and not o['tile'].startswith('retry:')}

def full_confusion(candidate):
    """Strict full-token match after a single contextual digit/letter substitution.
    Only inside an alphanumeric model token, with all surrounding tokens exact.
    Never rewrite source OCR or catalogue identities.
    """
    target=tokens(candidate['name'])
    for ev in candidate['evidence']:
        if ev['ocr_confidence']<.5: continue
        actual=tokens(ev['text'])
        if len(target)!=len(actual) or len(target)<2: continue
        diff=[(a,b) for a,b in zip(actual,target) if a!=b]
        if len(diff)!=1: continue
        a,b=diff[0]
        if len(a)!=len(b) or not any(c.isdigit() for c in b) or not any(c.isalpha() for c in b): continue
        pairs=[(x,y) for x,y in zip(a,b) if x!=y]
        if len(pairs)==1 and pairs[0] in {('5','s'),('0','o'),('1','i'),('1','l'),('8','b'),('2','z')}: return True
    return False

def rerank(before,after):
    if before['source_sha256']!=after['source_sha256']: raise ValueError('Different source')
    out=copy.deepcopy(after);out['mode']='v103_guarded_review';out['automatic_promotion']=False
    prev=[(r,original_ids(r)) for r in before['rows']]; curr=[original_ids(r) for r in after['rows']]
    audit=[]
    for i,r in enumerate(out['rows']):
        cs=r['candidates']; r['ranking_review_required']=True
        if len(cs)<2 or r['status']=='manual_review':continue
        old_top=cs[0]['name']; reason=None
        # Equal capped scores do not mean equal lexical fit.
        tied=[c for c in cs if c['score']==cs[0]['score']]
        support=[c for c in tied if full_confusion(c)]
        if len(tied)>1 and len(support)==1 and support[0] is not cs[0]:
            cs.remove(support[0]);cs.insert(0,support[0]);reason='full_context_confusion_tiebreak'
        if reason is None:
            matches=[(row,ids) for row,ids in prev if ids and ids&curr[i]]
            if len(matches)==1:
                old,ids=matches[0]
                # Avoid split, merged, or disjoint text regions.
                if ids==curr[i] and sum(bool(ids&j) for j in curr)==1 and old['candidates'] and old['status'] in ('weak_evidence','ambiguous','scope_review'):
                    oldkey=key(old['candidates'][0]['name']); former=next((c for c in cs if key(c['name'])==oldkey),None)
                    if former is not None and former is not cs[0] and cs[0]['score']<.86 and 0<cs[0]['score']-former['score']<=MAX_GAP:
                        cs.remove(former);cs.insert(0,former);reason='weak_retry_near_tie_preserve_prior_order'
        if reason:
            if r['status']!='scope_review':r['status']='ambiguous'
            audit.append(dict(region=r['id'],before=old_top,after=cs[0]['name'],reason=reason,review_required=True))
        # Never change excluded candidates, raw scores or confirmation flags.
    out['ranking_audit']=audit
    return out

def evaluate(report,ref,cat):
    """Use explicit order for a single matched cluster; retain legacy score
    aggregation for multiple clusters so no unvalidated cross-cluster rank is invented."""
    d=label_reference.compare(report,ref,cat);rows={r['id']:r for r in report['rows']}
    for x in d['details']:
        if len(x['regions'])!=1:continue
        r=rows[x['regions'][0]];names=[c['name'] for c in r['excluded_scope' if x['scope']=='excluded' else 'candidates']]
        x.update(top1=names[0] if names else None,top3=names[:3],top1_hit=any(key(n)==key(x['expected']) for n in names[:1]),top3_hit=any(key(n)==key(x['expected']) for n in names[:3]))
    for scope,s in d['summary'].items():
        xs=[x for x in d['details'] if x['scope']==scope];s.update(top1=sum(x['top1_hit'] for x in xs),top3=sum(x['top3_hit'] for x in xs),with_candidates=sum(bool(x['top1']) for x in xs))
    return d

def execute(saved,crops,receipt,catalog,out,reference=None):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    scan,blob,*_=read_saved(saved)
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)/'verified'
        result=retry_compare_v55.execute(saved,crops,receipt,catalog,base,reference)
        before=json.loads((base/'before.json').read_text());after=json.loads((base/'after.json').read_text())
    guarded=rerank(before,after);summary=dict(schema='jarvis-ranking-guard-v103',source_sha256=scan['source_sha256'],catalog_sha256=result['catalog_sha256'],receipt_sha256=result['receipt_sha256'],native_ocr_executed=False,independence_verified=False,automatic_promotion=False,changes=guarded['ranking_audit'],**FLAGS)
    if reference:
        ref=json.loads(read_input(reference));label_reference.validate(ref,scan,blob);cat=Catalog(catalog)
        summary.update(before=result['before'],after=result['after'],guarded=evaluate(guarded,ref,cat))
    out.mkdir(parents=True,exist_ok=False)
    for name,obj in [('report',guarded),('comparison',summary)]: (out/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    (out/'review.html').write_text(review_html(guarded,blob).replace('JARVIS V31','JARVIS V103').replace('Replay OCR, nie nowy skan.','Ranking eksperymentalny. Kolejność propozycji może różnić się od surowej punktacji. Wymaga ręcznej kontroli.'))
    (out/'MANIFEST.sha256').write_text(''.join(f'{digest(f.read_bytes())}  {f.name}\n' for f in sorted(out.iterdir())))
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('saved-scan','crops','receipt','catalog','out'):p.add_argument('--'+n,required=True)
    p.add_argument('--reference');a=p.parse_args();r=execute(a.saved_scan,a.crops,a.receipt,a.catalog,a.out,a.reference)
    print(json.dumps({k:(v['summary'] if k in ('before','after','guarded') else v) for k,v in r.items()},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
