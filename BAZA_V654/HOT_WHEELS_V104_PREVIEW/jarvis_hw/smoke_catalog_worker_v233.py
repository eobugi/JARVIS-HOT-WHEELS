"""Fixed offline catalog smoke subprocess; only a minimal result crosses boundary."""
import json,sys
from .smoke_worker_v226 import guard

EXPECTED=dict(priced=2,unpriced=23,historical_total_cents=4500,packing_delta_eur='-2.00',snapshots=1,bundles=3,missing_detected=True,corrupt_export_blocked=True,simulation=True,live_actions=False)

def main(argv=None):
    if (sys.argv[1:] if argv is None else argv):return 2
    sys.addaudithook(guard)
    try:
        from .fixture_catalog_v232 import rehearse
        result=rehearse()
        ok=result==EXPECTED and all(result[k] is EXPECTED[k] for k in ('missing_detected','corrupt_export_blocked','simulation','live_actions'))
    except Exception:ok=False
    print(json.dumps({'task':'catalog','passed':ok,'simulation':True}))
    return 0 if ok else 1
if __name__=='__main__':raise SystemExit(main())
