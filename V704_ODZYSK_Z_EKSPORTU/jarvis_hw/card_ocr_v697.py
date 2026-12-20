"""Batch OCR for automatically proposed labels. Raw OCR is not confirmation."""
import csv, io, subprocess, tempfile
from pathlib import Path
import cv2
import numpy as np
from .card_ocr_v695 import detect,label_regions


def scan(path):
    image=cv2.imread(str(path))
    if image is None:
        raise ValueError('unreadable image')
    regions=label_regions(image,detect(image))
    if not regions:
        return []
    if len(regions)>100:
        raise ValueError('too many regions')
    panels=[]
    for row in regions:
        l,t,r,b=row['label_box']
        crop=cv2.resize(image[t:b,l:r],(900,280),interpolation=cv2.INTER_CUBIC)
        hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
        # Dark blue printed text, not the bright blue header of the next card.
        ink=cv2.inRange(hsv,(95,35,0),(145,255,125))
        panel=255-ink
        panels.append(cv2.copyMakeBorder(panel,20,20,20,20,cv2.BORDER_CONSTANT,value=255))
        row.update(ocr_words=[],confirmed=False,valuation_allowed=False)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'labels.png'
        if not cv2.imwrite(str(p),np.vstack(panels)):
            raise OSError('could not write image')
        run=subprocess.run(['tesseract',str(p),'stdout','-l','eng','--psm','11','tsv'],capture_output=True,text=True,check=True,timeout=60)
    for word in csv.DictReader(io.StringIO(run.stdout),delimiter='\t'):
        if not word['text'].strip() or float(word['conf'])<0:
            continue
        idx=int(word['top'])//320
        if 0<=idx<len(regions):
            regions[idx]['ocr_words'].append({'text':word['text'],'confidence':float(word['conf'])})
    for row in regions:
        row['ocr_text']=' '.join(w['text'] for w in row['ocr_words'])
    return regions

if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser();p.add_argument('image');a=p.parse_args()
    print(json.dumps(scan(a.image),ensure_ascii=False,indent=2))
