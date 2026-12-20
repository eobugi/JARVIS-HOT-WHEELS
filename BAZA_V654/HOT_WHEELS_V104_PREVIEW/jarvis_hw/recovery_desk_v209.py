"""Offline recovery audit and M1 declaration workflow; no live routes."""
import argparse,json,hashlib,sqlite3,zipfile
from pathlib import Path
from . import legacy_triage_v205 as triage,legacy_inventory_v206 as inventory,legacy_recovery_v207 as recovery,m1_evidence_v208 as evidence
from .m1_preflight_v176 import preflight,acceptance_plan
ROOT=Path(__file__).resolve().parents[2]
LEGACY='JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW'
LOG='HOT_WHEELS_V104_PREVIEW/checkpoints/V204_LEGACY_REGRESSION.txt'

def audit(root=ROOT):
    root=Path(root);legacy=root/LEGACY
    t=triage.triage(inventory.regular(root,LOG).read_bytes());r=inventory.audit(legacy)
    archives=sorted(n for n in inventory.manifest(inventory.regular(root,'MANIFEST.sha256').read_bytes()) if n.endswith('.zip'))
    loc=inventory.locate(r,root,archives=archives);p=recovery.plan(legacy,loc)
    return dict(triage=t,release=r,location=loc,recovery=p,m1_preflight=preflight(root),m1_plan=acceptance_plan(),network_used=False,notification_sent=False)

def release_hash(root):return inventory.digest(inventory.regular(root,'MANIFEST.sha256').read_bytes())

def main(argv=None):
    p=argparse.ArgumentParser(description='JARVIS offline: najpierw fizyczny alarm iPhone, potem eBay DE. Zapis deklaracji, bez wysylki.');p.add_argument('action',choices=['audit','plan-m1','start','record','status','stage']);p.add_argument('--ledger');p.add_argument('--mode',choices=['simulation','operator_declaration'],default='simulation');p.add_argument('--step',choices=[x[0] for x in evidence.STEPS]);p.add_argument('--result',choices=['pass','fail','blocked']);p.add_argument('--check',action='append',default=[],choices=sorted({c for _,cs in evidence.STEPS for c in cs}));p.add_argument('--blocker',choices=evidence.BLOCKERS);p.add_argument('--confirm-declaration',action='store_true');p.add_argument('--dest');p.add_argument('--inbox');p.add_argument('--expected-head');a=p.parse_args(argv)
    try:
        if a.action=='audit':
            r=audit()
            if a.inbox:
                loc=inventory.locate_inbox(r['release'],a.inbox);r['inbox']=loc;r['inbox_recovery']=recovery.plan(ROOT/LEGACY,loc)
        elif a.action=='plan-m1':r=acceptance_plan()
        elif a.action=='stage':
            if not a.dest or not a.confirm_declaration:raise ValueError('Explicit staging approval required')
            if Path(a.dest).resolve().is_relative_to(ROOT.resolve()):raise ValueError('Destination outside release required')
            if a.inbox:
                report=inventory.audit(ROOT/LEGACY);loc=inventory.locate_inbox(report,a.inbox);r=recovery.stage(ROOT/LEGACY,a.inbox,a.dest,recovery.plan(ROOT/LEGACY,loc))
            else:r=recovery.stage(ROOT/LEGACY,ROOT,a.dest,audit()['recovery'])
        elif a.action=='start':
            if not a.ledger or not a.confirm_declaration:raise ValueError('Explicit approval required')
            path=Path(a.ledger)
            if path.resolve().is_relative_to(ROOT.resolve()):raise ValueError('Ledger outside release required')
            r=evidence.start(path,release_hash(ROOT),mode=a.mode)
        elif a.action=='status':r=evidence.status(a.ledger,a.expected_head)
        else:
            if not a.ledger or not a.confirm_declaration or not a.step or not a.result or len(a.check)!=len(set(a.check)):raise ValueError('Explicit declaration required')
            path=Path(a.ledger)
            if path.resolve().is_relative_to(ROOT.resolve()):raise ValueError('Ledger outside release required')
            r=evidence.record(path,a.step,a.result,{c:True for c in a.check},blocker=a.blocker,release_hash=release_hash(ROOT))
        print(json.dumps(r,ensure_ascii=True));return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError,sqlite3.Error,zipfile.BadZipFile):
        print('{"state":"local_error","network_used":false,"notification_sent":false}');return 2
if __name__=='__main__':raise SystemExit(main())
