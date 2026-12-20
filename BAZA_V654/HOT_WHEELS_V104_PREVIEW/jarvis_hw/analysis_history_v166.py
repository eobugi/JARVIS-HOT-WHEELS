"""Read-only verified index: group historical analyses by declared mode and listing."""
from .analysis_store_v165 import load
from .monitor_config_v140 import private_dir
from .transfer import hash_ok,encoded
from .workflow import digest
from .auction_watch_v119 import timestamp


def index(root):
    snapshots={};bundles={};errors=[]
    for p in sorted(private_dir(root).iterdir()):
        kind,_,key=p.stem.partition('_')
        if p.suffix!='.json' or kind not in ('snapshot','bundle') or not hash_ok(key):
            errors.append({'file':p.name,'reason':'unexpected_entry'});continue
        try:
            obj=load(root,kind,key)
            (snapshots if kind=='snapshot' else bundles)[key]=obj
        except (ValueError,OSError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):errors.append({'file':p.name,'reason':'invalid_record'})
    groups={}
    for key,s in snapshots.items():
        lid=s['link']['listing_id'];g=groups.setdefault((s['mode'],lid),[])
        g.append(dict(snapshot=key,title=s['approval']['selection']['title'],lot_sha256=s['link']['lot_sha256'],frozen_at=s['frozen_at'],quantity=s['link']['quantity'],bid_cents=s['link']['bid_cents'],shipping_cents=s['link']['shipping_cents'],analyses=[]))
    lookup={r['snapshot']:r for g in groups.values() for r in g}
    for key,b in bundles.items():
        sid=digest(encoded(b['arguments']['snapshot']));r=b['result']
        if sid not in lookup:
            errors.append({'file':f'bundle_{key}.json','reason':'missing_snapshot'});continue
        lookup[sid]['analyses'].append(dict(bundle=key,analysis_as_of=r['analysis_as_of'],priced=r['coverage']['priced'],unpriced=r['coverage']['unpriced'],inputs_sha256=r['inputs_sha256']))
    rows=[]
    for (mode,lid),g in sorted(groups.items()):
        for r in g:r['analyses'].sort(key=lambda a:(a['analysis_as_of'],a['bundle']))
        g.sort(key=lambda r:(timestamp(r['frozen_at']),r['snapshot']))
        rows.append(dict(mode=mode,listing_id=lid,snapshots=g,distinct_lots=len({r['lot_sha256'] for r in g})))
    return dict(schema='jarvis-analysis-history-v166',ok=not errors,errors=errors,groups=rows,verified_snapshots=len(snapshots),verified_bundles=len(bundles),historical_only=True,live_actions=False)
