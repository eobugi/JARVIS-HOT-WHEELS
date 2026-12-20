"""Offline readiness and input validation, not a proof of OAuth entitlement."""
import re,platform
from .alarm_trial_store_v216 import summary

def query_text(q):
    if not isinstance(q,str) or not 1<=len(q)<=100 or q!=q.strip() or any(ord(c)<32 or ord(c)==127 for c in q):raise ValueError('Invalid query')
    return q

def token_env(token):
    if not isinstance(token,str) or not 1<=len(token)<=8192 or any(not 33<=ord(c)<=126 for c in token):raise ValueError('Invalid token format')
    return {'JARVIS_EBAY_ACCESS_TOKEN':token}

def check_alarm_gate(path,manifest,mode):
    if mode not in ('local','simulation'):raise ValueError('Mode')
    if mode=='local' and (platform.system(),platform.machine())!=('Darwin','arm64'):raise ValueError('Apple Silicon required')
    s=summary(path,manifest,mode)
    if not s['trial_sequence_complete']:raise ValueError('Alarm sequence incomplete')
    return s['tag']
