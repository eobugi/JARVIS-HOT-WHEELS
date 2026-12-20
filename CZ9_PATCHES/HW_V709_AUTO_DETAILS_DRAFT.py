"""Experimental side-view crop proposals; no semantic identity confirmation."""
import re
import cv2
import numpy as np
from PIL import Image, ImageOps
from HW_V709_LOCAL_MARKS_DRAFT import Region, rank, region_bounds

def propose(image):
    if not isinstance(image, Image.Image) or min(image.size)<64 or image.width*image.height>24000000:
        raise ValueError('Invalid crop')
    a=np.asarray(ImageOps.exif_transpose(image).convert('RGB').resize((384,192)))
    gray=cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)
    circles=cv2.HoughCircles(cv2.medianBlur(gray,5),cv2.HOUGH_GRADIENT,1,65,param1=90,param2=24,minRadius=12,maxRadius=42)
    wheels=[] if circles is None else [(float(x),float(y),float(r)) for x,y,r in circles[0] if y>100 and x-r>0 and x+r<384 and y+r<192]
    pairs=[(a,b) for a in wheels for b in wheels if 95<b[0]-a[0]<300 and abs(a[1]-b[1])<18 and .65<a[2]/b[2]<1.5]
    if len(pairs)!=1: return dict(status='uncertain_geometry',regions=[],wheels=[])
    l,r=pairs[0]; x0=(l[0]+l[2])/384; x1=(r[0]-r[2])/384
    y1=(min(l[1]-l[2],r[1]-r[2]))/192
    if x1-x0<.12 or y1<.35: return dict(status='uncertain_geometry',regions=[],wheels=[])
    mid=(x0+x1)/2
    regions=[Region('body_upper','shape',(x0,.15,x1,.35)),Region('body_left','mark',(x0,.35,mid,y1)),Region('body_right','paint',(mid,.35,x1,y1))]
    try: region_bounds(regions)
    except ValueError: return dict(status='uncertain_geometry',regions=[],wheels=[])
    return dict(status='proposed',regions=regions,wheels=[l,r])

def fuse(visual,ocr_ids):
    if isinstance(ocr_ids,str) or any(not isinstance(x,str) or not x.strip() for x in ocr_ids): raise ValueError('Invalid OCR IDs')
    ids=set(ocr_ids); candidates=visual['candidates']; top=candidates[0]['variant'] if candidates else None
    status=visual['status']
    if status=='review_candidate' and ids and ids!={top}: status='ocr_conflict' if top not in ids else 'ocr_ambiguous'
    return dict(status=status,visual=visual,ocr_ids=sorted(ids),ocr_agrees=bool(top and ids=={top}),identity_confirmed=False,field_accuracy_measured=False)

def recognize(image,media,views,ocr_ids=()):
    if media != "body": raise ValueError("Only side-view body crops supported")
    geometry=propose(image)
    if geometry['status']!='proposed': return dict(status=geometry['status'],geometry=geometry,identity_confirmed=False,field_accuracy_measured=False)
    result=fuse(rank(image,media,views,geometry['regions']),ocr_ids)
    return dict(result,geometry=geometry)
