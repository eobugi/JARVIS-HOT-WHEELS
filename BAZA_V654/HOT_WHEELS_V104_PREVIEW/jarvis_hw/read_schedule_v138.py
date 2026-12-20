"""Bounded, injected read-only cycle scheduler; never delivers alerts."""
from .auction_watch_v119 import timestamp


def run(read, *, clock, wait, stopped, max_reads, interval_seconds, authorized=False):
    if authorized is not True: raise ValueError('Explicit read authorization required')
    if type(max_reads) is not int or not 1<=max_reads<=20 or type(interval_seconds) is not int or not 30<=interval_seconds<=3600: raise ValueError('Bounded schedule required')
    log=[];last=None
    for i in range(max_reads):
        if stopped(): return dict(state='stopped',reads=log)
        now=timestamp(clock())
        if last is not None and (now-last).total_seconds()<interval_seconds: return dict(state='clock_or_spacing_blocked',reads=log)
        try: result=read()
        except Exception: result={'state':'unavailable'}
        state=result.get('state') if isinstance(result,dict) else None
        log.append(dict(at=now.isoformat(timespec='seconds'),state='received' if state=='received' else 'unavailable'))
        if state!='received': return dict(state='source_unavailable',reads=log)
        last=now
        if i+1<max_reads:
            if stopped(): return dict(state='stopped',reads=log)
            wait(interval_seconds)
    return dict(state='complete',reads=log)
