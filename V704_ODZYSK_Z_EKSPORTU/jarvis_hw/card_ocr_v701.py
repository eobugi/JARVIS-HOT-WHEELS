"""Independent image preprocessing variants for line OCR, with raw evidence."""
import cv2,numpy as np,subprocess,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .card_ocr_v700 import bands
from .card_ocr_v695 import detect,label_regions


def panels(crop):
    scaled=cv2.resize(crop,None,fx=5,fy=5,interpolation=cv2.INTER_CUBIC)
    gray=cv2.cvtColor(scaled,cv2.COLOR_BGR2GRAY)
    hsv=cv2.cvtColor(scaled,cv2.COLOR_BGR2HSV)
    blue=255-cv2.inRange(hsv,(95,30,0),(145,255,155))
    _,bw=cv2.threshold(gray,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    # Compensate for italic printed lettering without altering source pixels.
    h,w=blue.shape
    matrix=np.float32([[1,.23,0],[0,1,0]])
    straight=cv2.warpAffine(blue,matrix,(w+round(h*.23),h),borderValue=255)
    sharp=cv2.addWeighted(gray,1.8,cv2.GaussianBlur(gray,(0,0),1.5),-.8,0)
    for name,p in [('gray',gray),('blue',blue),('otsu',bw),('straight',straight),('sharp',sharp)]:
        yield name,cv2.copyMakeBorder(p,16,16,16,16,cv2.BORDER_CONSTANT,value=255)


def scan(path):
    im=cv2.imread(str(path))
    if im is None: raise ValueError('unreadable image')
    regions=label_regions(im,detect(im))
    if len(regions)>100: raise ValueError('too many regions')
    jobs=[]
    with tempfile.TemporaryDirectory() as td:
        for i,row in enumerate(regions):
            row['reads']=[]
            for j,(l,t,r,b) in enumerate(bands(im,row)):
                for name,panel in panels(im[t:b,l:r]):
                    p=Path(td)/f'{i}_{j}_{name}.png'
                    if not cv2.imwrite(str(p),panel): raise OSError('cannot write panel')
                    jobs.append((i,j,name,p,[l,t,r,b]))
        def read(job):
            i,j,name,p,box=job
            run=subprocess.run(['tesseract',str(p),'stdout','-l','eng','--psm','7'],capture_output=True,text=True,check=True,timeout=12,env={**__import__('os').environ,'OMP_THREAD_LIMIT':'1'})
            return i,dict(band=j,variant=name,box=box,text=' '.join(run.stdout.split()))
        with ThreadPoolExecutor(max_workers=4) as pool:
            for i,result in pool.map(read,jobs): regions[i]['reads'].append(result)
    return regions
