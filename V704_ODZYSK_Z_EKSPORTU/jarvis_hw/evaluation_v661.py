"""Sample support by class and declared collection, without claiming independence."""
def support(calibration,holdout,*,min_cases_per_class=2,min_collections_per_class=2):
    for n in (min_cases_per_class,min_collections_per_class):
        if type(n) is not int or not 1<=n<=80: raise ValueError('invalid support minimum')
    splits={}; issues=[]
    for split,rows in (('calibration',calibration),('holdout',holdout)):
        rows=list(rows); counts={}
        for name,known in (('known',True),('unknown',False)):
            subset=[r for r in rows if (r['truth'] is not None)==known]
            c=len(subset); g=len({r['collection_id'] for r in subset})
            counts[name]=dict(cases=c,collections=g)
            if c<min_cases_per_class: issues.append(f'{split}:{name}:cases')
            if g<min_collections_per_class: issues.append(f'{split}:{name}:collections')
        splits[split]=counts
    return dict(splits=splits,issues=issues,ready=not issues,independence_verified=False)
