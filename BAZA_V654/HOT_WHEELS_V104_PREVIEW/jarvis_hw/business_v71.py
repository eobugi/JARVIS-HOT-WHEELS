"""Local CLI for replayable sessions, portfolio, budget, seller draft and isolated stock."""
import argparse,json
from .workflow import read_input
from .transfer import write_new
from . import lot_session_v67,collection_compare_v68,budget_plan_v69,seller_questions_v70,inventory_receipt_v71

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('session','compare','budget','seller','receipt'):
        a=sub.add_parser(cmd);a.add_argument('input');a.add_argument('--out',required=True)
        if cmd=='budget':a.add_argument('--plan',required=True)
        if cmd=='seller':a.add_argument('--ask-pickup',action='store_true')
        if cmd=='receipt':a.add_argument('--receipt',required=True);a.add_argument('--confirmed-isolated-export',action='store_true')
    a=p.parse_args();load=lambda x:json.loads(read_input(x));i=load(a.input)
    if a.cmd=='session':r=lot_session_v67.create(i)
    elif a.cmd=='compare':r=collection_compare_v68.compare(i)
    elif a.cmd=='budget':r=budget_plan_v69.plan(i,**load(a.plan))
    elif a.cmd=='seller':r=seller_questions_v70.draft(i,ask_pickup=a.ask_pickup)
    else:
        r=inventory_receipt_v71.export(i,load(a.receipt),a.out,confirmed=a.confirmed_isolated_export);print(json.dumps(r,ensure_ascii=False));return
    write_new(a.out,r)
if __name__=='__main__':main()
