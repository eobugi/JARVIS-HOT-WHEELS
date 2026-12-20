"""Strict non-secret operator configuration; no network, no automatic activation."""
import json, os, stat
from pathlib import Path
from .auction_alert_v121 import validate_profile
from .auction_watch_v119 import evaluate
from .transfer import encoded, write_new
from .workflow import digest

SCHEMA='jarvis-monitor-config-v140'

def private_file(path):
    p=Path(path); s=p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_mode & 0o077 or s.st_uid!=os.getuid() or s.st_nlink!=1:
        raise ValueError('Private regular file required')
    return p

def private_dir(path):
    p=Path(path); s=p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_mode & 0o077 or s.st_uid!=os.getuid():
        raise ValueError('Private directory required')
    return p

def validate(cfg):
    if not isinstance(cfg,dict) or set(cfg)!={'schema','profile','query','interval_seconds','max_reads'} or cfg['schema']!=SCHEMA: raise ValueError('Config schema')
    q=cfg['query']
    if not isinstance(q,str) or not 1<=len(q)<=100 or not q.strip() or any(ord(c)<32 or ord(c)==127 for c in q): raise ValueError('Query')
    if type(cfg['interval_seconds']) is not int or not 30<=cfg['interval_seconds']<=3600 or type(cfg['max_reads']) is not int or not 1<=cfg['max_reads']<=20: raise ValueError('Schedule limits')
    profile=cfg['profile'];validate_profile(profile)
    t='2026-01-01T00:00:00Z'
    evaluate({'schema':'jarvis-auction-snapshot-v119','captured_at':t,'source':'manual_review','rows':[]},profile['policy'],t)
    return digest(encoded(cfg))

def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError('Duplicate JSON key')
        result[k]=v
    return result

def load(path):
    p=private_file(path);private_dir(p.parent)
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_mode&0o077 or s.st_uid!=os.getuid() or s.st_nlink!=1: raise ValueError('Private file required')
        raw=f.read(65537)
    if len(raw)>65536: raise ValueError('Config too large')
    cfg=json.loads(raw,object_pairs_hook=unique);validate(cfg);return cfg

def create(path,cfg,*,approved=False):
    if approved is not True: raise ValueError('Explicit local approval required')
    key=validate(cfg);private_dir(Path(path).parent);write_new(path,cfg);return key
