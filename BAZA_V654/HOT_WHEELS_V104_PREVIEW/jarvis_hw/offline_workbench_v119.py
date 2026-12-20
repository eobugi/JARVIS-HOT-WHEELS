"""CLI for targeted OCR import/replay and auction snapshots. No external actions."""
import argparse,json
from pathlib import Path
from .workflow import read_input,digest
from .transfer import write_new,encoded
from .targeted_import_v115 import verify,collect,import_results
from .tesseract_v116 import execute,decode_tsv
from .targeted_replay_v118 import compare
from .auction_watch_v119 import evaluate


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    def args(n,keys):
        x=sub.add_parser(n)
        for k in keys:x.add_argument('--'+k,required=True)
        return x
    args('vision-capture',['scan','report','crops','journal','swift','out'])
    args('tesseract-capture',['scan','report','crops','out'])
    args('tesseract-replay',['scan','report','crops','capture','photo','reference','catalog','out'])
    w=args('auction-preview',['snapshot','policy','as-of','out']);w.add_argument('--previous')
    a=p.parse_args();obj=lambda q:json.loads(read_input(q))
    if a.cmd=='auction-preview':v=evaluate(obj(a.snapshot),obj(a.policy),a.as_of,obj(a.previous) if a.previous else None)
    else:
        scan,report=obj(a.scan),obj(a.report);plan=verify(scan,report,a.crops)
        if a.cmd=='vision-capture':
            capture=collect(scan,report,a.crops,a.journal,swift=a.swift);v=dict(capture=capture,receipt=import_results(scan,plan,capture['results'],'apple_vision'))
        elif a.cmd=='tesseract-capture':print(json.dumps(execute(scan,report,a.crops,a.out)));return
        else:
            folder=Path(a.capture);raw=read_input(folder/'raw.tsv');meta=obj(folder/'metadata.json');rows=decode_tsv(raw,plan['files']);receipt=obj(folder/'receipt.json')
            if meta['raw_sha256']!=digest(raw) or meta['plan_sha256']!=digest(encoded(plan)) or rows!=obj(folder/'rows.json'):raise ValueError('Capture evidence mismatch')
            v=compare(scan,plan,rows,receipt,read_input(a.photo),obj(a.reference),a.catalog)
    write_new(a.out,v)
if __name__=='__main__':main()
