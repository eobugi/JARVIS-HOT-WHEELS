"""Self-contained reproducible historical analysis and comparable assumptions."""
import json
from .historical_valuation_v161 import evaluate
from .workflow import digest
from .transfer import encoded

SCHEMA='jarvis-historical-bundle-v162'
def build(snapshot,inputs,as_of,costs,scenarios,*,max_age=90,min_sales=3):
    args=dict(snapshot=snapshot,inputs=inputs,as_of=as_of,costs=costs,scenarios=scenarios,max_age=max_age,min_sales=min_sales)
    result=evaluate(**args)
    payload=dict(schema=SCHEMA,arguments=args,result=result)
    return json.loads(encoded(dict(payload,sha256=digest(encoded(payload)))))

def verify(bundle):
    if not isinstance(bundle,dict) or bundle.get('schema')!=SCHEMA:raise ValueError('Bundle schema')
    expected=build(**bundle['arguments'])
    if encoded(expected)!=encoded(bundle):raise ValueError('Bundle mismatch')
    return expected['result']

def compare(first,second):
    a,b=verify(first),verify(second)
    # Compare assumptions only; different evidence/date/policy is not an apples-to-apples result.
    fields=('snapshot_sha256','inputs_sha256','analysis_as_of','coverage')
    if any(a[k]!=b[k] for k in fields):raise ValueError('Different evidence, date or coverage policy')
    from decimal import Decimal
    am={r['assumptions']['name']:r for r in a['scenarios']};bm={r['assumptions']['name']:r for r in b['scenarios']}
    if am.keys()!=bm.keys():raise ValueError('Scenario names must match')
    rows=[]
    for name in sorted(am):
        x,y=am[name],bm[name];xc=x['hypothetical_historical_ceiling_eur'];yc=y['hypothetical_historical_ceiling_eur']
        rows.append(dict(name=name,before=x,after=y,hypothetical_ceiling_delta_eur=str(Decimal(yc)-Decimal(xc)) if xc is not None and yc is not None else None))
    return dict(schema='jarvis-historical-comparison-v162',first_sha256=first['sha256'],second_sha256=second['sha256'],rows=rows,mode=a['mode'],historical_only=True,live_actions=False)
