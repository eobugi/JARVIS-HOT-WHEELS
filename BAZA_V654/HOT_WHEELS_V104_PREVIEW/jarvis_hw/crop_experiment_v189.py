"""Offline crop experiment CLI; no change to production ranking or alarms."""
import argparse,json
from pathlib import Path
from .crop_ocr_v185 import execute
from .crop_geometry_v186 import map_lines
from .crop_metrics_v187 import evaluate
from .crop_consensus_v188 import inspect
from .workflow import read_input,digest
from .transfer import write_new
from .rank import Catalog


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('ocr','analyze'):
        a=sub.add_parser(cmd)
        for n in ('photo','report','bundle','ocr-dir'):a.add_argument('--'+n,required=True)
        if cmd=='ocr':a.add_argument('--exe',default='tesseract')
        else:
            for n in ('reference','catalog','out'):a.add_argument('--'+n,required=True)
    a=p.parse_args();blob=read_input(a.photo);report=json.loads(read_input(a.report))
    if a.cmd=='ocr':print(json.dumps(execute(blob,report,a.bundle,a.ocr_dir,a.exe)));return
    mapped=map_lines(blob,report,a.bundle,a.ocr_dir);ref=json.loads(read_input(a.reference));metrics=evaluate(blob,report,mapped,ref);options=inspect(mapped,Catalog(a.catalog));write_new(a.out,dict(schema='jarvis-crop-experiment-v189',catalog_sha256=digest(read_input(a.catalog)),mapped=mapped,metrics=metrics,options=options));print(json.dumps({k:metrics[k] for k in ('labels','by_mode','any_mode_exact')}))
if __name__=='__main__':main()
