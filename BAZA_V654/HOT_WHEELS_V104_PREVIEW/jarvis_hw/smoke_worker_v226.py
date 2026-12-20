"""Fixed offline smoke operations. Python audit guard is not an OS sandbox."""
import json
import sys

TASKS = ('alarms', 'ebay')


def guard(event, args):
    if event.startswith(('socket.', 'subprocess.', 'ctypes.')) or event in ('os.system', 'os.exec', 'os.posix_spawn', 'os.fork', 'os.forkpty'):
        raise PermissionError('Offline smoke guard')


def alarm_ok(r):
    t, l = r['trial'], r['legacy']
    return (t['mode'] == 'simulation' and t['trial_sequence_complete'] is True
            and t['physical_verified'] is False and t['ebay_authorized'] is False
            and t['trials']['urgent']['receipt_state'] == 'acknowledged'
            and l['messages'] == ['normal', 'urgent']
            and l['notifications_sent'] is False and r['network_used'] is False
            and r['notification_sent'] is False)


def ebay_ok(r):
    d = r['read']
    return (d['mode'] == 'simulation' and d['state'] == 'received' and d['rows'] == 1
            and d['source_authenticated'] is False and d['prices_are_sold'] is False
            and r['reviewed'] is True and r['network_used'] is False
            and r['notification_sent'] is False)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in TASKS: return 2
    sys.addaudithook(guard)
    try:
        if args[0] == 'alarms':
            from .alarm_trial_cli_v219 import rehearsal
            ok = alarm_ok(rehearsal())
        else:
            from .ebay_acceptance_v224 import demo
            ok = ebay_ok(demo())
    except Exception:
        ok = False
    print(json.dumps({'task': args[0], 'passed': bool(ok), 'simulation': True}))
    return 0 if ok else 1

if __name__ == '__main__': raise SystemExit(main())
