"""Run V105/V106/V107/V109 as one isolated saved-OCR experiment; no native OCR."""
import argparse,json,tempfile,shutil
from pathlib import Path
from .workflow import read_input,digest
from .rank import Catalog
from .offline_v105 import replay
from .fusion_v106 import Fusion
from .ranking_guard_v103 import evaluate
from .visible_cards_v107 import propose,overlay
from .variants import load_refs
from .variant_gate_v109 import triage

def execute(report,scan,photo,reference,catalog,variant_refs,out):
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    obj=lambda p:json.loads(read_input(p));blob=read_input(photo);ref=obj(reference)
    a=replay(obj(report),obj(scan),blob,ref,catalog)
    cat=Catalog(catalog);r=Fusion(cat).apply(a['report']);m=evaluate(r,ref,cat);m['false_top1_eligible']=sum(bool(x['top1']) and not x['top1_hit'] for x in m['details'] if x['scope']=='eligible')
    b=dict(before=a['after'],after=m,report=r,native_ocr_executed=False,independence_verified=False)
    c=propose(blob,r);refs,h=load_refs(variant_refs);d=triage(r,refs,h)
    out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix='.v109-',dir=out.parent))
    try:
        for n,v in [('V105',a),('V106',b),('V107',c),('V109',d)]: (tmp/(n+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
        (tmp/'V107_overlay.png').write_bytes(overlay(blob,c))
        metadata=dict(schema='jarvis-offline-series-v109',native_ocr_executed=False,independence_verified=False,visual_identity_verified=False,inputs={n:digest(read_input(p)) for n,p in [('report',report),('scan',scan),('photo',photo),('reference',reference),('catalog',catalog),('variant_refs',variant_refs)]},before=a['before']['summary'],after=m['summary'],false_top1_eligible=m['false_top1_eligible'],visible_proposals=len(c['regions']),rejected_anchors=len(c['rejected']),variant_options=sum(len(x['options']) for x in d['rows']))
        (tmp/'summary.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n');(tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(p.read_bytes())}  {p.name}\n' for p in sorted(tmp.iterdir())))
        if out.exists():raise FileExistsError(out)
        tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return metadata

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('report','scan','photo','reference','catalog','variant-refs','out'):p.add_argument('--'+n,required=True)
    a=p.parse_args();print(json.dumps(execute(a.report,a.scan,a.photo,a.reference,a.catalog,a.variant_refs,a.out),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
