"""Offline review of V234 smoke JSON supplied through stdin; no network."""
import argparse
import json
import sys
from .smoke_report_v235 import LIMIT
from .smoke_review_v237 import review
from .smoke_archive_v238 import archive


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected-manifest',required=True)
    p.add_argument('--expected-count',required=True,type=int)
    p.add_argument('--archive-dir',default=None)
    a=p.parse_args(argv)
    try:
        raw=sys.stdin.buffer.read(LIMIT+1)
        r=review(raw,a.expected_manifest,a.expected_count)
        if a.archive_dir is not None:
            r['archive']=archive(raw,a.expected_manifest,a.expected_count,a.archive_dir)
        print(json.dumps(r,sort_keys=True,ensure_ascii=True))
        return 0 if r['offline_pass_reported'] else 1
    except (ValueError,TypeError,OSError,RecursionError):
        print('{"state":"review_rejected","details_omitted":true}')
        return 2

if __name__=='__main__':raise SystemExit(main())
