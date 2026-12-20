"""Local prospective ranking benchmark. Review suggestions only, no production changes."""
import argparse,json
from .rank_protocol_v200 import freeze,verify
from .study_seal_v196 import check
from .rank_capture_v201 import replay_capture
from .rank_metrics_v203 import measure,rates,COUNTS
from .study_operator_v199 import read,pairs
from .transfer import encoded,write_new
from .workflow import digest
from .evidence import FLAGS

def evaluate(protocol,anchor,catalog,sealed,seal_hash,cohort,engine,captures):
    verify(protocol,anchor,catalog)
    check(protocol['ocr_plan'],protocol['ocr_anchor'],sealed,seal_hash,cohort)
    if engine not in ('tesseract','vision') or len(captures)!=len(cohort):raise ValueError('Complete cohort and one engine required')
    photos=[];provenance=set();totals={n:dict.fromkeys(COUNTS,0) for n in ('baseline','rescue')}
    for i,(_,ref) in enumerate(cohort):
        meta,cat,reports=replay_capture(sealed,seal_hash,i,engine,captures[i],catalog)
        provenance.add((meta['mode'],meta['engine_version'],meta['platform']))
        results={n:measure(report,ref,cat) for n,report in reports.items()}
        for n in totals:
            for k,v in results[n]['totals'].items():totals[n][k]+=v
        photos.append(dict(index=i,capture=meta,results=results))
    if len(provenance)!=1:raise ValueError('Mixed capture provenance or versions')
    mode,version,system=next(iter(provenance))
    verify(protocol,anchor,catalog)
    return dict(schema='jarvis-rank-study-v204',protocol_sha256=anchor,seal_sha256=seal_hash,kind=sealed['kind'],engine=engine,mode=mode,engine_version=version,platform=system,photos=photos,totals=totals,rates={n:rates(t) for n,t in totals.items()},independence_verified=False,automatic_promotion=False,physical_recognition_measured=False,**FLAGS)

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('freeze','score'):
        a=s.add_parser(cmd);a.add_argument('--catalog',required=True);a.add_argument('--out',required=True)
        if cmd=='score':
            for name in ('protocol','anchor','seal','seal-hash','engine'):a.add_argument('--'+name,required=True)
            a.add_argument('--pair',nargs=2,action='append',required=True);a.add_argument('--capture',action='append',required=True)
    a=p.parse_args()
    d=freeze(a.catalog) if a.cmd=='freeze' else evaluate(read(a.protocol),a.anchor,a.catalog,read(a.seal),a.seal_hash,pairs(a.pair),a.engine,a.capture)
    write_new(a.out,d);print(digest(encoded(d)))
if __name__=='__main__':main()
