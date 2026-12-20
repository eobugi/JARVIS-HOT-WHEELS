"""Aggregate disjoint reviewed groups without silently dropping incomplete groups."""
from regression_matrix_v260 import validate_groups

def summarize(inventory, selected, results):
    inventory=validate_groups(inventory)
    selected=tuple(selected)
    if not selected or len(set(selected))!=len(selected) or any(k not in inventory for k in selected):
        raise ValueError('invalid selection')
    if set(results)-set(selected):raise ValueError('unexpected result')
    rows=[]
    for key in selected:
        expected=inventory[key][1]
        record=results.get(key)
        state='missing'
        if record is not None:
            state='invalid'
            if isinstance(record,dict) and record.get('group')==key:
                r=record.get('result',{})
                p=record.get('process',{})
                if isinstance(r,dict) and isinstance(p,dict):
                    state=r.get('state','invalid')
                    if state=='passed' and not (p.get('state')=='exited' and type(p.get('returncode')) is int and p['returncode']==0 and type(r.get('ran')) is int and r['ran']==expected and type(r.get('expected')) is int and r['expected']==expected and all(type(r.get(k)) is int and r[k]==0 for k in ('failures','errors','skipped','expected_failures','unexpected_successes'))):
                        state='invalid'
                    if state not in ('passed','failed','timeout','incomplete','invalid'):state='invalid'
        rows.append(dict(group=key,expected=expected,state=state))
    return dict(groups=rows,selected_expected=sum(r['expected'] for r in rows),passed=sum(r['expected'] for r in rows if r['state']=='passed'),all_selected_passed=all(r['state']=='passed' for r in rows),all_inventory_selected=set(selected)==set(inventory),scope='offline regression only; not live M1 acceptance')
