"""Explicit Pushover test delivery. Credentials only from environment; no automatic sending."""
import os,re,time,math,urllib.request,urllib.parse,urllib.error
from .trust_v435 import context
from .browse_transport_v251 import decode_response
URL='https://api.pushover.net/1/messages.json'
VALIDATE='https://api.pushover.net/1/users/validate.json'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def http(req):
    try:
        with urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=context())).open(req,timeout=10) as r:return r.status,r.read(65537),r.headers
    except urllib.error.HTTPError as e:
        with e:return e.code,e.read(65537),e.headers

def valid_provider_id(key,priority):
    pattern = '[A-Za-z0-9]{30}' if priority=='urgent' else '[a-zA-Z0-9]{1,128}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}'
    return bool(re.fullmatch(pattern,key))

def _success(data):
    return type(data.get('status')) is int and data['status']==1 and data.get('errors',[])==[]

def send(message,priority,*,authorized=False,request=http,env=None,remaining=None,monotonic=time.monotonic,sound=None):
    if authorized is not True:raise ValueError('Explicit authorization required')
    env=os.environ if env is None else env
    token=env.get('JARVIS_PUSHOVER_TOKEN');user=env.get('JARVIS_PUSHOVER_USER');device=env.get('JARVIS_PUSHOVER_DEVICE')
    if not token or not user or not device or not re.fullmatch(r'[A-Za-z0-9]{30}',token) or not re.fullmatch(r'[A-Za-z0-9]{30}',user) or not re.fullmatch(r'[A-Za-z0-9_-]{1,25}',device):raise ValueError('Missing or invalid credentials')
    if priority not in ('normal','urgent') or not isinstance(message,str) or not 1<=len(message)<=1024:raise ValueError('Invalid notification')
    if sound is not None and sound not in ('incoming','cashregister','magic'):raise ValueError('Unsupported explicit sound')
    if remaining is not None and (type(remaining) is not int or remaining<=0):raise ValueError('Invalid remaining time')
    started=monotonic() if remaining is not None else None
    if remaining is not None and (type(started) not in (int,float) or not math.isfinite(started)):return {'state':'failed'}
    fields=dict(token=token,user=user,device=device,title='JARVIS HOT WHEELS',message=message,priority=0)
    if priority=='urgent':
        if type(remaining) is not int or remaining<30:raise ValueError('Urgent alarm needs >=30 seconds remaining')
        fields.update(priority=2,retry=30,expire=min(remaining,120),sound='siren')
    if sound is not None:fields['sound']=sound
    # Validate the selected device before sending: invalid device names can broadcast.
    validation=urllib.request.Request(VALIDATE,data=urllib.parse.urlencode(dict(token=token,user=user,device=device)).encode(),method='POST')
    try:
        status,raw,_=request(validation)
        if type(status) is not int or status!=200 or not isinstance(raw,bytes) or len(raw)>65536:return {'state':'failed'}
        data=decode_response(raw)
        if not _success(data) or not isinstance(data.get('devices'),list) or any(not isinstance(d,str) for d in data['devices']) or data['devices'].count(device)!=1:return {'state':'failed'}
    except Exception:return {'state':'failed'}
    if started is not None:
        end=monotonic()
        if type(end) not in (int,float) or not math.isfinite(end):return {'state':'failed'}
        elapsed=end-started
        if not math.isfinite(elapsed) or elapsed<0:return {'state':'failed'}
        left=remaining-math.ceil(elapsed)
        if left<=0 or (priority=='urgent' and left<30):return {'state':'failed'}
        if priority=='urgent':fields['expire']=min(left,120)
    req=urllib.request.Request(URL,data=urllib.parse.urlencode(fields).encode(),method='POST',headers={'Content-Type':'application/x-www-form-urlencoded'})
    try:status,raw,headers=request(req)
    except Exception:return {'state':'unknown'}
    if type(status) is not int or not 100<=status<=599:return {'state':'unknown'}
    if status==429:
        # Do not assume generic 429 is safe to retry automatically.
        return {'state':'failed'}
    if status in (400,401,403):return {'state':'failed'}
    if type(status) is not int or status!=200 or not isinstance(raw,bytes) or len(raw)>65536:return {'state':'unknown'}
    try:
        data=decode_response(raw);key=data.get('receipt') if priority=='urgent' else data.get('request')
        if _success(data) and isinstance(key,str) and valid_provider_id(key,priority):return {'state':'accepted','provider_id':key,'acknowledged':False}
    except (ValueError,TypeError,AttributeError):pass
    return {'state':'unknown'}

def receipt_status(receipt,*,diagnostics=False,authorized=False,request=http,env=None):
    if authorized is not True:raise ValueError('Explicit authorization required')
    env=os.environ if env is None else env;token=env.get('JARVIS_PUSHOVER_TOKEN')
    if not token or not re.fullmatch(r'[A-Za-z0-9]{30}',token) or not isinstance(receipt,str) or not re.fullmatch(r'[A-Za-z0-9]{30}',receipt):raise ValueError('Invalid receipt or token')
    url='https://api.pushover.net/1/receipts/'+receipt+'.json?'+urllib.parse.urlencode({'token':token})
    try:
        status,raw,_=request(urllib.request.Request(url,method='GET'))
        if type(status) is not int or status!=200 or not isinstance(raw,bytes) or len(raw)>65536:return {'state':'unknown'}
        data=decode_response(raw)
        if not _success(data):return {'state':'unknown'}
        ack,expired=data.get('acknowledged'),data.get('expired')
        if type(ack) is not int or type(expired) is not int or (ack,expired) not in ((1,0),(0,1),(0,0)):return {'state':'unknown'}
        result={'state':{(1,0):'acknowledged',(0,1):'expired',(0,0):'pending'}[(ack,expired)],'receipt':receipt}
        if diagnostics:
            for field in ('last_delivered_at','acknowledged_at','expires_at'):
                value=data.get(field)
                if type(value) is int and 0<value<2**40:result[field]=value
        return result
    except Exception:pass
    return {'state':'unknown'}
