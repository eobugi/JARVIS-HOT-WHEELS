"""Isolated eBay DE acceptance after alarm trials; offline demo is default-safe."""
import argparse,getpass,json,warnings,tempfile,sqlite3
from pathlib import Path
from . import ebay_trial_store_v222 as ledger, ebay_review_v223 as reviewer, alarm_trial_store_v216 as alarms
from .ebay_gate_v220 import check_alarm_gate,token_env
from .ebay_read_v221 import read_once,utc,http
from .runtime_preflight_v215 import preflight,state_directory
from .alarm_trial_cli_v219 import consent
from .transfer import write_new
ROOT=Path(__file__).resolve().parents[2]

def execute(path,alarm_path,manifest,mode,token,*,authorized=False,request=http,clock=utc):
    if authorized is not True or (mode=='simulation' and request is http):raise ValueError('Explicit consent and mock for simulation required')
    tag=check_alarm_gate(alarm_path,manifest,mode);token_env(token);q=ledger.claim(path,manifest,mode,tag)
    result=read_once(q,token,authorized=True,request=request,clock=clock);ledger.finish(path,manifest,mode,result)
    return ledger.status(path,manifest,mode)

def demo():
    h='0'*64;mode='simulation';t='2026-01-01T00:00:00Z';end='2026-01-01T01:00:00+00:00'
    row=dict(itemId='v1|123456789012|0',title='Hot Wheels Sammlung TEST',buyingOptions=['AUCTION'],currentBidPrice={'currency':'EUR','value':'20.00'},shippingOptions=[{'shippingCost':{'currency':'EUR','value':'5.00'}}],itemEndDate=end)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'read.sqlite';a=Path(d)/'alarm.sqlite';alarms.create(a,h,mode)
        # Only synthetic ledger; no send or receipt lookup.
        for pr in ('normal','urgent'):
            alarms.claim(a,h,mode,pr);alarms.finish(a,h,mode,pr,'accepted','R'*30 if pr=='urgent' else None)
            with alarms.store(a,h,mode) as (db,_):db.execute('UPDATE trials SET observed=1 WHERE priority=?',(pr,))
        with alarms.store(a,h,mode) as (db,_):db.execute("UPDATE trials SET poll_state='acknowledged',polled=? WHERE priority='urgent'",(t,))
        ledger.create(p,h,mode,check_alarm_gate(a,h,mode),'Hot Wheels Sammlung')
        result=execute(p,a,h,mode,'fixture',authorized=True,request=lambda req:(200,json.dumps({'total':1,'itemSummaries':[row]}).encode(),{}),clock=lambda:t)
        rev=reviewer.confirm(p,h,mode,t,'123456789012',20,2000,500,end,active=True,destination=True,confirmed=True)
        return dict(read=result,reviewed=rev['operator_declared'],network_used=False,notification_sent=False)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['demo','start','read','status','options','review']);p.add_argument('--state-dir');p.add_argument('--expected-manifest');p.add_argument('--query',default='Hot Wheels Sammlung');p.add_argument('--confirm-live',action='store_true');p.add_argument('--listing');p.add_argument('--quantity',type=int);p.add_argument('--bid-cents',type=int);p.add_argument('--shipping-cents',type=int);p.add_argument('--ends-at');a=p.parse_args(argv)
    try:
        if a.action=='demo':r=demo()
        else:
            if not a.expected_manifest:raise ValueError('External manifest anchor required')
            d=state_directory(ROOT,a.state_dir);c=preflight(ROOT,d,a.expected_manifest);h=c['manifest_sha256'];mode='local';path=d/'ebay_trial_v224.sqlite';alarm=d/'alarm_trial_v219.sqlite'
            if not c['local_ready']:raise ValueError('Local runtime not ready')
            tag=check_alarm_gate(alarm,h,mode)
            if a.action!='start':ledger.check_session(path,h,mode,tag)
            if a.action=='start':ledger.create(path,h,mode,tag,a.query);r=ledger.status(path,h,mode)
            elif a.action=='status':r=ledger.status(path,h,mode)
            elif a.action=='options':r=reviewer.options(path,h,mode,utc())
            elif a.action=='review':
                if not consent('SPRAWDZILEM AKTYWNOSC CENE WYSYLKE TERMIN I LICZBE AUT'):return 1
                ev=reviewer.confirm(path,h,mode,utc(),a.listing,a.quantity,a.bid_cents,a.shipping_cents,a.ends_at,active=True,destination=True,confirmed=True)
                write_new(d/'ebay_review_v224.json',ev);r={'state':'review_saved','operator_declared':True,'notification_sent':False}
            else:
                if ledger.status(path,h,mode)['state']!='new':raise ValueError('Read already reserved')
                if not a.confirm_live or not consent('ODCZYT EBAY DE'):return 1
                with warnings.catch_warnings():
                    warnings.simplefilter('error',getpass.GetPassWarning);token=getpass.getpass('JARVIS_EBAY_ACCESS_TOKEN: ')
                r=execute(path,alarm,h,mode,token,authorized=True)
        print(json.dumps(r,ensure_ascii=True));return 0 if not isinstance(r,dict) or r.get('state') in (None,'new','received','empty','no_reviewable_rows','review_saved') else 1
    except (OSError,ValueError,TypeError,KeyError,EOFError,sqlite3.Error,getpass.GetPassWarning):print('{"state":"local_error","details_omitted":true}');return 2
if __name__=='__main__':raise SystemExit(main())
