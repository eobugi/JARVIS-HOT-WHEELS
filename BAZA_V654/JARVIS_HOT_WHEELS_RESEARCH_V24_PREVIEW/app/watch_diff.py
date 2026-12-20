"""EBAY67: compare two manually captured snapshots, never infer sale/disappearance."""
from .browser_capture import parse
from .search import iso
from .profit import money

def compare(old_text,new_text,old_on,new_on):
    if iso(old_on)>=iso(new_on):raise ValueError('Nowa obserwacja musi mieć późniejszą datę')
    old={r['id']:r for r in parse(old_text,old_on)}; new={r['id']:r for r in parse(new_text,new_on)}
    if any(r['date']!=old_on for r in old.values()) or any(r['date']!=new_on for r in new.values()):raise ValueError('Daty wierszy muszą odpowiadać migawkom')
    out=[]
    for key in sorted(old.keys()|new.keys()):
        a=old.get(key);b=new.get(key);delta=None
        if a is None:state='newly_observed'
        elif b is None:state='not_in_new_sample'
        elif a['title']!=b['title'] or a['kind']!=b['kind']:state='review_changed_identity'
        elif a['total'] is not None and b['total'] is not None:
            delta=str(money(b['total'])-money(a['total']));state='lower_total' if money(b['total'])<money(a['total']) else 'higher_total' if money(b['total'])>money(a['total']) else 'same_total'
        else:state='not_comparable'
        out.append(dict(id=key,url=(b or a)['url'],title=(b or a)['title'],state=state,old_total=a['total'] if a else None,new_total=b['total'] if b else None,delta=delta,sold_inferred=False))
    return out
