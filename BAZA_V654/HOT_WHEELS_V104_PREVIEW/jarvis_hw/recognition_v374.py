"""Conservative OCR review desk: replay existing crops, not automatic identification."""
import argparse, json, re
from collections import defaultdict
from pathlib import Path
from .rank import Catalog, identity_tokens, key, GENERIC
from .evidence import FLAGS, box_valid
from .variants import validate_refs, codes, ordinals, ordinal_conflict
from .workflow import digest
from .transfer import encoded, write_new

# V370: preserve token boundaries and explicitly separate model years from other digits.
def signature(text):
    t=identity_tokens(text)
    if len(t)>1 and re.fullmatch(r'(19|20)\d{2}',t[0]):
        t[0]=t[0][-2:]
    return tuple(t)

def family(s):
    return s[1:] if len(s)>1 and re.fullmatch(r'\d{2}',s[0]) else s

class ReviewIndex:
    def __init__(self,catalog):
        self.names=defaultdict(list);self.families=defaultdict(list)
        for item in catalog.names.values():
            for name in sorted({r['name'] for r in item['eligible']+item['excluded']}):
                s=signature(name)
                if len(s)<2 or ' '.join(s) in GENERIC:continue
                entry=dict(name=name,eligible=bool(item['eligible']),excluded=bool(item['excluded']))
                self.names[s].append(entry);self.families[family(s)].append(entry)

    def exact(self,text):
        t=signature(text);raw=identity_tokens(text);matches=[]
        # A leading full year can occur after surrounding OCR noise too.
        for i in range(len(t)):
            for j in range(i+2,min(len(t),i+14)+1):
                s=signature(' '.join(raw[i:j])); options=self.names.get(s,[])
                for e in options:
                    n=identity_tokens(e['name']);first=raw[i]
                    if len(first)==4 and len(n[0])==4 and first.isdigit() and n[0].isdigit() and first!=n[0]:continue
                    matches.append((i,j,e))
        return [e for i,j,e in matches if not any(a<=i and j<=b and (a,b)!=(i,j) for a,b,_ in matches)]

# V371: use repeated exact text as a clue, not independent observations or approval.
def review(index,reads,baseline):
    if not isinstance(reads,list) or not reads or len(reads)>16:raise ValueError('One crop, bounded reads required')
    if len({(r['source_sha256'],tuple(r['box'])) for r in reads})!=1 or len({r['profile'] for r in reads})!=len(reads):raise ValueError('Mixed crops or profiles')
    hits=defaultdict(set);entries={};lines=[]
    for r in reads:
        for l in r['lines']:
            if not box_valid(l['box']) or type(l['confidence']) not in (int,float) or not 0<=l['confidence']<=1:raise ValueError('Invalid OCR line')
            lines.append(l)
            if l['confidence']<.30:continue
            for e in index.exact(l['text']):
                k=e['name'];hits[k].add(r['profile']);entries[k]=e
    corroborated=[entries[k] for k,h in hits.items() if len(h)>=2]
    names=[c['name'] for c in baseline['candidates']];blocked=[];top=names[0] if names else None
    if baseline['status']=='scope_review' or baseline.get('excluded_scope') or any(e['excluded'] or not e['eligible'] for e in corroborated):
        blocked.append('scope_unresolved')
    if len(corroborated)>1:blocked.append('multiple_exact_names')
    if len(corroborated)==1 and not blocked:
        exact=corroborated[0]['name']
        if top and signature(top)!=signature(exact):blocked.append('exact_and_rank_disagree')
        else:top=exact
        names=list(dict.fromkeys([exact]+names))
    # V372: missing year on a casting family must not silently resolve to a specific casting.
    relatives=[]
    if top:
        sig=signature(top);relatives=index.families.get(family(sig),[])
        distinct={signature(e['name']) for e in relatives}
        if len(distinct)>1 and (len(corroborated)!=1 or signature(corroborated[0]['name'])!=sig or sig==family(sig)):
            blocked.append('model_year_unresolved')
    if blocked:top=None
    return dict(preferred_review_name=top,candidates=names,exact_clues=[dict(name=k,profiles=sorted(h)) for k,h in sorted(hits.items())],family_alternatives=relatives,blocks=blocked,source_sha256=reads[0]['source_sha256'],crop_box=reads[0]['box'],lines=lines,independent_reads=False,confirmed=False,**FLAGS)

# V373: reference clues are separate from physical variant review; no automatic price assignment.
def variant_options(result,refs):
    validate_refs(refs,strict_source=False)
    names={signature(n) for n in result['candidates']};observed={c for l in result['lines'] if l['confidence']>=.5 for c in codes(l['text'])};known={r['code'] for r in refs};observed &= known
    numbers={n for l in result['lines'] if l['confidence']>=.5 for n in ordinals(l['text'])};out=[]
    for r in refs:
        if signature(r['casting']) not in names:continue
        conflicts=[]
        if observed-{r['code']}:conflicts.append('different_code')
        if any(ordinal_conflict(numbers,r.get(k,'')) for k in ('series_no','collector_no')):conflicts.append('different_number')
        out.append(dict(reference=r,code_clue=r['code'] in observed,conflicts=conflicts,variant_confirmed=False))
    return sorted(out,key=lambda r:(len(r['conflicts']),not r['code_clue'],r['reference']['code']))

def reviewed_prices(result,lot,sku,vault_path,as_of,*,mode,reviewed=False):
    from . import market_data_v364 as vault, fresh_valuation_v319 as fresh, sold_evidence_v59 as sold
    if reviewed is not True:raise ValueError('Explicit physical variant review required')
    cars=sold.validate_lot(lot);row=next((r for r in lot['rows'] if r['id']==sku and r['status']=='distinct'),None)
    if row is None or row['photo']!=result['source_sha256'] or signature(row['casting'])!=signature(row['reviewed_name']):raise ValueError('Reviewed row/photo mismatch')
    # Explicit human linkage is required: no claim that source hash alone proves the crop correspondence.
    packets,stats=vault.packets_for(vault_path,lot,as_of,mode=mode)
    price=next(r for r in fresh.coverage(lot,packets,as_of)['rows'] if r['sku']==sku)
    return dict(price=price,vault=stats,manual_crop_link=True,source_verified=False,pricing_approved=False)

# V374: replay frozen development material. Ground truth only enters scoring after review.
def replay(report,catalog_path,refs):
    if report['schema']!='jarvis-collection-ocr-v314' or report['catalog_sha256']!=digest(Path(catalog_path).read_bytes()):raise ValueError('Catalog/report mismatch')
    index=ReviewIndex(Catalog(catalog_path));out=[]
    for row in report['manual']:
        reads=[r for r in report['reads'] if r['id'].startswith('crop%02d_'%row['index'])]
        res=review(index,reads,row);opts=variant_options(res,refs)
        expected=signature(row['reference']);top=res['preferred_review_name'];correct=bool(top and signature(top)==expected)
        out.append(dict(index=row['index'],reference=row['reference'],baseline_correct=row['top_correct'],correct=correct,variant_options=opts,**res))
    metrics=dict(crops=len(out),baseline_top1=sum(r['baseline_correct'] for r in out),top1=sum(r['correct'] for r in out),wrong_top1=sum(bool(r['preferred_review_name']) and not r['correct'] for r in out),abstained=sum(not r['preferred_review_name'] for r in out))
    return dict(schema='jarvis-recognition-v374',input_sha256=digest(encoded(report)),rows=out,metrics=metrics,independent_holdout=False,new_ocr_run=False,**FLAGS)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report');p.add_argument('catalog');p.add_argument('refs');p.add_argument('out');a=p.parse_args();r=replay(json.loads(Path(a.report).read_text()),a.catalog,json.loads(Path(a.refs).read_text()));write_new(a.out,r);print(json.dumps(r['metrics']))
if __name__=='__main__':main()
