"""Conservative review gate, never an identity confirmation."""
def gate(row,minimum=.70,margin=.06):
    choices=row.get('candidates',[])
    if not choices or choices[0]['combined']<minimum:state='unknown_or_weak'
    elif len(choices)<2:state='insufficient_comparison'
    elif choices[0]['combined']-choices[1]['combined']<margin:state='ambiguous'
    elif not choices[0].get('reviewed',False):state='provisional'
    else:state='review_required'
    return dict(row,review_state=state,confirmed=False,valuation_allowed=False)
