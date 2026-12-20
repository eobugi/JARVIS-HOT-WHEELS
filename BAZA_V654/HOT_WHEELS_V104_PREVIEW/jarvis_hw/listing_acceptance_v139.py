"""M1 one-shot acceptance: live read, manual review, explicit send; no bidding or daemon."""
import argparse,getpass,json,os,sys,warnings
from datetime import datetime,timezone
from pathlib import Path
from .reviewed_auction_v130 import capture
from .listing_review_v135 import candidates,review
from .alarm_permit_v136 import preview
from .one_shot_v137 import deliver
from .auction_workbench_v124 import load
from .transfer import write_new
from .auction_alert_v121 import validate_profile
from .auction_watch_v119 import evaluate


def utc(): return datetime.now(timezone.utc).isoformat(timespec='seconds')


def session(profile,ledger,*,query,clock,ask,show,read,transport,env,evidence_dir):
    validate_profile(profile)
    now=clock();evaluate(dict(schema='jarvis-auction-snapshot-v119',captured_at=now,source='manual_review',rows=[]),profile['policy'],now)
    if ask('Wpisz ODCZYT aby wykonać jeden odczyt eBay DE: ')!='ODCZYT': return {'state':'cancelled'}
    cap=read(query,authorized=True,env=env,clock=clock)
    if cap.get('state')!='received': return {'state':'source_unavailable'}
    raw=cap['raw'];stamp=cap['captured_at'];show(candidates(raw,stamp,clock()))
    listing=ask('ID wybranej aukcji lub STOP: ')
    if listing=='STOP': return {'state':'cancelled'}
    quantity=int(ask('Ręcznie sprawdzona liczba samochodów: '))
    yes=ask('Sprawdź aktywność, koszt wysyłki do Ciebie, cenę, termin i liczbę aut. Wpisz SPRAWDZONE: ')
    if yes!='SPRAWDZONE': return {'state':'cancelled'}
    ev=review(raw,stamp,listing,quantity,clock(),confirmed=True)
    permit=preview(ev,profile,clock());show(permit)
    confirm=ask('Aby wysłać jeden alarm wpisz SEND oraz pełny kod zatwierdzenia: ')
    if confirm!='SEND '+permit['approval_code']: return {'state':'cancelled'}
    # Save approval evidence before attempting transport. Never overwrite.
    path=Path(evidence_dir)/('approval_'+permit['approval_code']+'.json')
    write_new(path,dict(evidence=ev,permit=permit,profile=profile))
    return deliver(ledger,permit,ev,profile,confirm,clock=clock,authorized=True,transport=transport,env=env)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--confirm-live',action='store_true');p.add_argument('--query',default='Hot Wheels Sammlung');p.add_argument('--profile',required=True);p.add_argument('--state-dir',required=True);a=p.parse_args(argv)
    if not a.confirm_live:p.error('Explicit live flag required')
    # User interaction must use controlling terminal, not redirected stdin.
    try:
        with open('/dev/tty','r',encoding='utf-8') as tty_in, open('/dev/tty','w',encoding='utf-8') as tty_out, warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            def ask(prompt):
                tty_out.write(prompt);tty_out.flush();line=tty_in.readline()
                if not line:raise EOFError()
                return line.strip()
            def show(x):
                tty_out.write(json.dumps(x,ensure_ascii=True,indent=2)+'\n');tty_out.flush()
            d=Path(a.state_dir);d.mkdir(mode=0o700,exist_ok=True)
            if d.is_symlink() or d.stat().st_mode & 0o077:raise ValueError('Use private state directory')
            # Get both sets of credentials before capture, no secrets written or printed.
            env=dict(os.environ)
            for k in ('JARVIS_EBAY_ACCESS_TOKEN','JARVIS_PUSHOVER_TOKEN','JARVIS_PUSHOVER_USER','JARVIS_PUSHOVER_DEVICE'):
                if not env.get(k):env[k]=getpass.getpass(k+': ')
            from .pushover_v127 import send
            result=session(load(a.profile),d/'one_shot.sqlite',query=a.query,clock=utc,ask=ask,show=show,read=capture,transport=send,env=env,evidence_dir=d)
    except (ValueError,OSError,EOFError,getpass.GetPassWarning,TypeError,KeyError):result={'state':'configuration_or_review_error'}
    # Receipt stays local; stdout is safe for the ordinary clipboard diagnostics.
    print(json.dumps({'state':result['state'],'acknowledged':False}));return 0 if result['state'] in ('accepted','cancelled') else 1
if __name__=='__main__':raise SystemExit(main())
