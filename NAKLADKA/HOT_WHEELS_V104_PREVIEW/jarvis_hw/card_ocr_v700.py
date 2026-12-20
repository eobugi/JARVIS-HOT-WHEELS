"""Locate dark printed label bands inside the existing card proposals."""
import cv2
import numpy as np


def bands(image, region):
    l,t,r,b=region['label_box']; w=r-l
    # The title is normally centred; avoid the logo and age mark.
    a=l+round(.28*w); z=l+round(.88*w)
    crop=image[t:b,a:z]
    if crop.size==0: return []
    hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
    mask=cv2.inRange(hsv,(95,35,0),(145,255,140))
    count,labels,stats,_=cv2.connectedComponentsWithStats(mask)
    clean=np.zeros_like(mask)
    for i,(x,y,cw,ch,area) in enumerate(stats[1:],1):
        if 2<=ch<=max(5,w*.075) and 1<=cw<=w*.18 and area>=3:
            clean[labels==i]=255
    hist=(clean>0).sum(axis=1).astype(float)
    h=max(3,round(w*.035)); scores=np.convolve(hist,np.ones(h),mode='same')
    peaks=[]
    for _ in range(2):
        y=int(scores.argmax())
        if scores[y]<max(10,w*.07): break
        pad=max(7,round(w*.048)); top=max(0,y-pad); bottom=min(len(hist),y+pad+1)
        peaks.append((a,t+top,z,t+bottom))
        scores[max(0,y-2*pad):min(len(hist),y+2*pad+1)]=0
    return peaks
