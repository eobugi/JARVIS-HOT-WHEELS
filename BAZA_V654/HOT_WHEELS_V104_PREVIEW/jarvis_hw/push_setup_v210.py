"""Offline setup observations; never credentials or acceptance proof."""
FIELDS=('account','email_verified','iphone_registered','received_reported','normal_sound','forwarding_disabled','silent_disabled','focus_disabled','urgent_sound','urgent_ack','critical_sound')
VALUES=('yes','no','unknown')

def assess(observations):
    if type(observations) is not dict or set(observations)-set(FIELDS) or any(v not in VALUES for v in observations.values()):raise ValueError('Invalid observation')
    s={k:observations.get(k,'unknown') for k in FIELDS}
    if s['iphone_registered']=='yes' and s['account']!='yes':raise ValueError('Inconsistent account')
    if s['normal_sound']=='yes' and s['received_reported']!='yes':raise ValueError('Sound without receipt')
    if s['urgent_ack']=='yes' and s['iphone_registered']!='yes':raise ValueError('No device')
    if s['account']!='yes':next_step='account'
    elif s['email_verified']!='yes':next_step='email_verified'
    elif s['iphone_registered']!='yes':next_step='iphone_registered'
    elif s['normal_sound']!='yes':next_step='normal_sound_retest'
    elif s['urgent_sound']!='yes' or s['urgent_ack']!='yes':next_step='urgent_retest'
    else:next_step='local_m1_acceptance'
    return dict(observations=s,next_step=next_step,scope='operator_report_only',physical_acceptance=False,ebay_ready=False,network_used=False)
