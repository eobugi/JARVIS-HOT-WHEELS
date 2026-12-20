"""V14: one read-only diagnostic; actual photos and transcribed historical rows.
No external network, no business database, no claim of physical identification.
"""
import json,sys
from pathlib import Path
from hashlib import sha256
from . import device_check, research_acceptance, group_layout_hint, group_packet, group_review, product_research_review
ROOT=Path(__file__).resolve().parents[1]

def group_checks(root, native=False, recognize=None):
    out=[]
    for name,expected in [('collection_8.webp',8),('collection_7.webp',7)]:
        item={'file':name,'expected_visible_regions':expected,'physical_count_confirmed':False,'variant_confirmed':False,'ocr_status':'not_run'}
        try:
            blob=(root/'examples/group_acceptance'/name).read_bytes()
            hint=group_layout_hint.propose(blob)
            packet=group_packet.build(blob,hint['layout'])
            m,parts=group_packet.read(packet)
            item.update(source_sha256=sha256(blob).hexdigest(),proposed_regions=hint['regions'],layout=hint['layout'],crop_integrity=(len(parts)==hint['regions'] and m['source_sha256']==sha256(blob).hexdigest()),layout_count_matches=hint['regions']==expected,previously_used_fixture=True)
            if native or recognize is not None:
                try:
                    r=group_review.review(packet,recognize)
                    item.update(ocr_status='simulated' if recognize is not None else 'executed',recognized_candidates=r['recognized'],ocr_rows=r['rows'])
                except (ValueError,OSError) as exc:item.update(ocr_status='failed',ocr_error=str(exc))
            item['ok']=item['crop_integrity'] and item['layout_count_matches']
        except (ValueError,OSError) as exc:item.update(ok=False,error=str(exc))
        out.append(item)
    return out

def market_check(root):
    try:
        text=(root/'examples/group_acceptance/toyota_transcribed.txt').read_text(encoding='utf-8')
        r=product_research_review.prepare(text,'GRX22')
        selected=product_research_review.reviewed(text,'GRX22',None,['2','10'],True)
        return {'ok':len(r['rows'])==11 and r['germany_only'] and selected['weighted_mean_item_eur']=='4.53' and not selected['approved_for_pricing'], 'source':'transcribed historical user-supplied rows; not raw page or live data','rows':len(r['rows']),'selected_rows':2,'mean_eur':selected['weighted_mean_item_eur'],'germany_only':r['germany_only'],'verified':False,'approved_for_pricing':False}
    except (ValueError,OSError,KeyError) as exc:return {'ok':False,'error':str(exc)}

def run(root=ROOT,request_native=True):
    device=device_check.report();result={'device':device,'external_network_used':False,'business_database_used':False,'fixture_scope':'previously used photographs and historical transcribed rows; HTTP fixture synthetic','native_ocr_required':bool(request_native),'live_ebay_tested':False}
    if not device['release']['ok']:
        return dict(result,ok=False,status='blocked_integrity')
    native=request_native and sys.platform=='darwin' and device['swift_present']
    result['http']=research_acceptance.run(root)
    result['groups']=group_checks(root,native=native)
    result['market']=market_check(root)
    result['local_checks_ok']=result['http']['ok'] and all(x['ok'] for x in result['groups']) and result['market']['ok']
    result['native_ocr_completed']=all(x['ocr_status']=='executed' for x in result['groups'])
    # Execution is not an accuracy metric; no ground-truth model labels for these crops.
    result['native_ocr_accuracy_verified']=False
    result['ok']=result['local_checks_ok'] and (not request_native or result['native_ocr_completed'])
    result['status']='passed_requested_checks' if result['ok'] else 'native_ocr_pending_or_failed' if result['local_checks_ok'] else 'local_checks_failed'
    return result

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--offline-only',action='store_true');args=p.parse_args()
    r=run(request_native=not args.offline_only);print(json.dumps(r,ensure_ascii=False,indent=2));sys.exit(0 if r['ok'] else 1)
