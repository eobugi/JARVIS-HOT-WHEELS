"""Verify before executing fixed smoke tasks, never advance live acceptance."""
import re
from pathlib import Path
from .release_verify_v212 import verify
from .smoke_environment_v225 import inspect_runtime
from .smoke_runner_v227 import run_task
from .push_setup_v210 import assess
import json
ROOT = Path(__file__).resolve().parents[2]


def run_smoke(expected_manifest, *, timeout=45):
    if not isinstance(expected_manifest, str) or not re.fullmatch('[a-f0-9]{64}', expected_manifest):
        raise ValueError('Manifest anchor required')
    integrity = verify(ROOT, expected_manifest)
    runtime = inspect_runtime()
    observations = assess(json.loads((ROOT/'PUSHOVER_RESUME_V214.json').read_text())) if integrity['complete'] else None
    ready = integrity['complete'] and runtime['python_supported'] and runtime['sqlite'] and runtime['tls_context']
    tasks = []
    if ready:
        for task in ('alarms', 'ebay'):
            result = run_task(task, timeout)
            tasks.append(result)
            if result['state'] != 'passed': break
    return {'integrity': {'complete': integrity['complete'], 'matched': integrity['matched'], 'expected': integrity['expected'], 'manifest_sha256': integrity['manifest_sha256']},
            'runtime': runtime, 'tasks': tasks,
            'smoke_passed': len(tasks) == 2 and all(t['state'] == 'passed' for t in tasks),
            'next_pushover_step': observations['next_step'] if observations else 'verify_release',
            'physical_alarm_verified': False, 'live_ebay_verified': False, 'history': 'PARTIAL'}
