"""Experimental detector for blue Hot Wheels cards. Offline, no database writes."""
import cv2
import numpy as np


def detect(image):
    height, width = image.shape[:2]
    if height * width > 24_000_000 or min(height,width)<100:
        raise ValueError('unsupported image size')
    mask = cv2.inRange(cv2.cvtColor(image, cv2.COLOR_BGR2HSV), (88,80,40), (125,255,255))
    k=max(3,round(width*.008)) | 1
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((k,k),np.uint8))
    _,_,stats,_=cv2.connectedComponentsWithStats(mask)
    boxes=[]
    for x,y,w,h,area in stats[1:]:
        x,y,w,h,area=map(int,(x,y,w,h,area))
        if area<height*width*.002 or w<width*.07 or h<w*.35 or h>w*1.5:
            continue
        boxes.append((x,y,w,h))
    return sorted(boxes,key=lambda b:(b[1],b[0]))


def label_regions(image, boxes):
    H,W=image.shape[:2]
    regions=[]
    for x,y,w,h in boxes:
        l=max(0,x-round(w*.13)); r=min(W,x+round(w*.85))
        t=min(H,y+round(w*.87)); b=min(H,y+round(w*1.18))
        if r>l and b>t:
            regions.append({'blue_box':[x,y,w,h],'label_box':[l,t,r,b]})
    return regions
