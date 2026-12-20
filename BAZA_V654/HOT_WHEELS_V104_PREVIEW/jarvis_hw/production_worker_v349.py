"""Fixed synthetic business smoke, with Python audit guard (not an OS sandbox)."""
import json
import sys
from pathlib import Path
from .smoke_worker_v226 import guard


def run():
    from . import business_flow_v344 as flow
    p = Path(__file__).resolve().parents[1] / 'checkpoints/v340_344/demo_inputs'
    result = flow.run((p/'source.json').read_bytes(), '2026-12-11T09:00:00+01:00',
                      '2026-12-11T09:00:01+01:00', 'synthetic_fixture',
                      *[flow.load_local(p/(x+'.json')) for x in ('reviews','single-policy','collection-policy','costs','alarm-policy')])
    flow.export(result, Path('business-output'))
    flow.verify_output(Path('business-output'))
    m, q = result['meta'], result['queue']
    return (m['summary']==dict(full=0,intents=2,listings=3,partial=1,review=0,single=1)
            and len(m['review_tasks'])==1 and m['source']=='synthetic_fixture'
            and m['live_network'] is False and m['notifications_sent'] is False
            and m['automatic_bid'] is False and m['purchase_approved'] is False
            and q['notifications_sent'] is False and q['deduplication_applied'] is False)


def main():
    sys.addaudithook(guard)
    try: ok=run() is True
    except Exception: ok=False
    print(json.dumps(dict(task='business',passed=ok,simulation=True)))
    return 0 if ok else 1


if __name__=='__main__': raise SystemExit(main())
