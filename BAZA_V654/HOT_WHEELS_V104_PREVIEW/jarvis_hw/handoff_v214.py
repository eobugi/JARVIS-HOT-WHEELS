"""Read-only resume desk. No calls to providers, no secret inputs."""
import argparse,json
from pathlib import Path
from .push_setup_v210 import assess
from .push_diagnostics_v211 import plan
from .release_verify_v212 import verify
from .chat_export_v213 import audit_file
ROOT=Path(__file__).resolve().parents[2]

def resume(root=ROOT):
    state=json.loads((Path(root)/'PUSHOVER_RESUME_V214.json').read_text())
    return dict(setup=assess(state),diagnostic=plan(state),priority=['normal_sound_retest','urgent_retest','local_m1_acceptance','ebay_authorized_read'],history='PARTIAL',network_used=False)

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('action',choices=['resume','verify','chat']);p.add_argument('--root',default=str(ROOT));p.add_argument('--expected-manifest');p.add_argument('--export');p.add_argument('--title');p.add_argument('--first');p.add_argument('--last');a=p.parse_args(argv)
    try:
        if a.action=='resume':r=resume(a.root)
        elif a.action=='verify':r=verify(a.root,a.expected_manifest)
        else:r=audit_file(a.export,title=a.title,first=a.first,last=a.last)
        print(json.dumps(r,ensure_ascii=False));return 0 if r.get('complete',r.get('structural_match',True)) else 1
    except (OSError,ValueError,TypeError):print('{"state":"local_error","network_used":false}');return 2
if __name__=='__main__':raise SystemExit(main())
