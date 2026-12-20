"""Explain safe continuation of the existing budget; no automatic recovery or reset."""
from .monitor_recovery_v240 import inspect
from .auction_watch_v119 import timestamp
from datetime import timedelta

def plan(cfg,directory,now):
    t=timestamp(now);s=inspect(cfg,directory);state=s['state'];earliest=None
    if state=='healthy':
        if not s['reads']:
            action='check_existing_schedule_start_before_authorized_tick'
        else:
            last=timestamp(s['reads'][-1][1]);finished=timestamp(s['committed'][-1]['finished_at'])
            due=max(last+timedelta(seconds=s['interval_seconds']),finished)
            earliest=due.isoformat(timespec='seconds')
            action='wait_or_check_clock' if t<due else 'existing_budget_authorized_tick_only'
    elif state=='complete':action='budget_exhausted_no_reset'
    elif state=='stopped':action='stopped_no_restart'
    elif state=='unreadable':action='preserve_files_manual_diagnosis'
    else:action='stop_worker_preserve_evidence_no_retry'
    return dict(snapshot=s,next_action=action,earliest_existing_tick=earliest,automatic_retry=False,automatic_reset=False,alarm_allowed_by_plan=False,requires_operator=True)
