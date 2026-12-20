"""Strict schema for pasted V234 smoke results; never echo rejected input."""
import json
import re

LIMIT = 8192
TASKS = ('alarms', 'ebay', 'catalog')
RUNTIME_FLAGS = ('apple_silicon', 'python_supported', 'sqlite', 'tls_context',
                 'pillow_available', 'tesseract_on_path', 'swift_on_path')
FIELDS = {'integrity', 'runtime', 'tasks', 'smoke_passed', 'next_pushover_step',
          'physical_alarm_verified', 'live_ebay_verified', 'history', 'catalog_requested'}


def require(condition):
    if not condition:
        raise ValueError('Invalid smoke report')


def exact(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys))


def unique(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out)
        out[key] = value
    return out


def parse(raw):
    require(type(raw) is bytes and 0 < len(raw) <= LIMIT)
    try:
        r = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
        if r == {'state': 'local_error', 'details_omitted': True}:
            require(r['details_omitted'] is True)
            return r
        exact(r, FIELDS)
        for k in ('smoke_passed', 'physical_alarm_verified', 'live_ebay_verified', 'catalog_requested'):
            require(type(r[k]) is bool)
        require(r['physical_alarm_verified'] is False and r['live_ebay_verified'] is False and r['history'] == 'PARTIAL')
        i = r['integrity']
        exact(i, ('complete','expected','matched','manifest_sha256'))
        require(type(i['complete']) is bool and type(i['expected']) is int and type(i['matched']) is int)
        require(0 <= i['matched'] <= i['expected'] <= 100000 and i['expected'] > 0)
        require(not i['complete'] or i['matched'] == i['expected'])
        require(type(i['manifest_sha256']) is str and re.fullmatch('[a-f0-9]{64}', i['manifest_sha256']))
        rt = r['runtime']
        exact(rt, (*RUNTIME_FLAGS, 'python_version'))
        require(all(type(rt[k]) is bool for k in RUNTIME_FLAGS))
        require(type(rt['python_version']) is str and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}', rt['python_version']))
        require(rt['python_supported'] == (tuple(map(int,rt['python_version'].split('.'))) >= (3,10,0)))
        require(r['next_pushover_step'] == ('normal_sound_retest' if i['complete'] else 'verify_release'))
        ready = i['complete'] and all(rt[k] for k in ('python_supported','sqlite','tls_context'))
        tasks = r['tasks']
        plan = TASKS if r['catalog_requested'] else TASKS[:2]
        require(type(tasks) is list and len(tasks) <= len(plan))
        require(bool(tasks) == ready)
        for pos, t in enumerate(tasks):
            exact(t, ('task','state'))
            require(t['task'] == plan[pos] and t['state'] in ('passed','failed','timeout'))
            require(t['state'] == 'passed' or pos == len(tasks)-1)
        passed = len(tasks) == len(plan) and all(t['state'] == 'passed' for t in tasks)
        require(not (tasks and len(tasks)<len(plan) and tasks[-1]['state']=='passed'))
        require(r['smoke_passed'] == passed)
        return r
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):
        raise ValueError('Invalid smoke report') from None
