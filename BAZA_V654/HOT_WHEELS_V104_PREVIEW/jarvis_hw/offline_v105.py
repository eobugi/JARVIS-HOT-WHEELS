"""Saved report comparison only; never invokes native Vision or uses labels for ranking."""
import argparse,json
from pathlib import Path
from .rank import Catalog
from .distorted_v105 import Distorted
from .ranking_guard_v103 import evaluate
from .label_reference import validate
from .workflow import digest,read_input
from .transfer import write_new

def replay(report,scan,photo,ref,catalog):
    validate(ref,scan,photo)
    if report['source_sha256']!=scan['source_sha256'] or digest(photo)!=scan['source_sha256']:raise ValueError('Photo provenance mismatch')
    cat=Catalog(catalog);after=Distorted(cat).apply(report)
    def metrics(r):
        ev=evaluate(r,ref,cat)
        ev['false_top1_eligible']=sum(bool(x['top1']) and not x['top1_hit'] for x in ev['details'] if x['scope']=='eligible')
        return ev
    return dict(schema='jarvis-distorted-replay-v105',native_ocr_executed=False,independence_verified=False,source_sha256=scan['source_sha256'],catalog_sha256=digest(read_input(catalog)),before=metrics(report),after=metrics(after),report=after)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('report','scan','photo','reference','catalog','out'):p.add_argument('--'+n,required=True)
    a=p.parse_args();obj=lambda n:json.loads(read_input(n));write_new(a.out,replay(obj(a.report),obj(a.scan),read_input(a.photo),obj(a.reference),a.catalog))
if __name__=='__main__':main()
