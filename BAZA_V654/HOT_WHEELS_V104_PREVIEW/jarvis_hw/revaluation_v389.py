"""Offline fixed-price eligibility transitions. No transport or purchase actions."""
from decimal import Decimal
from . import market_changes_v354 as market
from .opportunity_alert_v334 import LEVEL, SOUNDS, validate_policy
from .auction_watch_v119 import timestamp


def tier(row, policy):
    if row is None:
        return None
    profit = Decimal(row['valuation']['forecast']['profit_before_tax_eur']) * 100
    if profit < policy['min_profit_cents']:
        return None
    return 'exceptional' if not row['partial'] and profit >= policy['exceptional_profit_cents'] else 'interesting'


def candidates(report, prior, current, previous, policy, occupied):
    """Only compare successive captures of the same stable, still available listing.

    A transition is evidence of changed eligibility, not proof of the cause or sale.
    Initial baseline stays quiet. Dedupe and shared limits belong to the journal.
    """
    validate_policy(policy)
    if prior is None or previous is None:
        return []
    old_rows = {r['id']: r for r in previous['snapshot']['rows']}
    new_rows = {r['id']: r for r in current['snapshot']['rows']}
    old_rank = {r['id']: r for r in prior['fixed']['fixed_ranking']['ranked']}
    old_state = {r['id']: r['state'] for k in ('review_queue', 'excluded')
                 for r in prior['fixed']['fixed_ranking'][k]}
    result = []
    for r in report['fixed']['fixed_ranking']['ranked']:
        key = r['id']
        if key in occupied or key not in old_rows or key not in new_rows:
            continue
        old, new = old_rows[key], new_rows[key]
        if any(old[k] != new[k] for k in ('title','url','format','declared_quantity','currency','ends_at')):
            continue
        if old['status'] == 'ended' or new['status'] == 'ended' or new['format'] != 'fixed':
            continue
        if new['ends_at'] is not None and timestamp(new['ends_at']) <= timestamp(report['as_of']):
            continue
        if market.total(new) is None or market.total(old) != market.total(new):
            continue
        before, after = tier(old_rank.get(key), policy), tier(r, policy)
        if after is None or (before is not None and LEVEL[before] >= LEVEL[after]):
            continue
        reason = 'eligibility_escalated' if before else 'valuation_became_eligible'
        result.append(dict(id=key,url=r['url'],title=r['title'],event=reason,drop_cents=None,
                           category=after,sound=SOUNDS[after],
                           profit_before_tax_eur=r['valuation']['forecast']['profit_before_tax_eur'],
                           current_total_cents=r['current_total_cents'],delivery_status='not_sent',
                           review_required=True,kind_key='fixed',
                           previous_valuation_state=old_state.get(key,'ranked' if key in old_rank else 'unknown'),
                           previous_category=before))
    return result


def cycle(registry,journal,sales,c,confirmations,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents,*,mode,auction_evidence=None):
    """V384 identity verification plus V369 atomic journal, with revaluation enabled."""
    from pathlib import Path
    from . import review_monitor_v384 as review, market_monitor_v369 as monitor
    if len({Path(p).resolve() for p in (registry,journal,sales)})!=3:
        raise ValueError('Separate stores required')
    reviews,bundles=review.resolve(registry,c,confirmations,now,auction_evidence=auction_evidence)
    return monitor.cycle(journal,sales,c,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents,mode=mode,revaluation=True)
