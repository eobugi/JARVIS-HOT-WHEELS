"""One short local smoke command, safe summary for clipboard; no secrets."""
import argparse
import json
from .smoke_plan_v228 import run_smoke


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected-manifest', required=True)
    p.add_argument('--timeout', type=int, default=45)
    a = p.parse_args(argv)
    try:
        if not 1 <= a.timeout <= 120: raise ValueError('Bad timeout')
        r = run_smoke(a.expected_manifest, timeout=a.timeout)
        print(json.dumps(r, ensure_ascii=True, sort_keys=True))
        return 0 if r['smoke_passed'] else 1
    except (OSError, ValueError, TypeError, KeyError):
        print('{"state":"local_error","details_omitted":true}')
        return 2

if __name__ == '__main__': raise SystemExit(main())
