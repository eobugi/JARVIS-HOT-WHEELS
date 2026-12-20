"""Experimental blue-card top-edge cues. Not a physical count or object detector."""
from PIL import Image

def propose(im):
    w,h=im.size;s=min(1,420/max(w,h));a=im.convert('RGB').resize((max(1,round(w*s)),max(1,round(h*s))))
    W,H=a.size;p=a.load();mask=[[b>80 and b>r*1.35 and b>g*1.06 for r,g,b in (p[x,y] for x in range(W))] for y in range(H)]
    hits=[]
    for y in range(2,H-4):
        x=0
        while x<W:
            if not (mask[y][x] and not mask[y-2][x]):x+=1;continue
            start=x
            while x<W and mask[y][x] and not mask[y-2][x]:x+=1
            end=x
            if end-start<max(8,W*.035) or end-start>W*.40:continue
            if sum(mask[y+3][k] for k in range(start,end))/(end-start)<.72:continue
            hits.append((start/W,y/H,end/W,(y+4)/H))
    # Merge nearby edges across scanlines, but keep separate horizontal spans.
    out=[]
    for b in sorted(hits,key=lambda x:-(x[2]-x[0])):
        if any(abs(b[1]-a[1])<.025 and max(0,min(b[2],a[2])-max(b[0],a[0]))>.35*min(b[2]-b[0],a[2]-a[0]) for a in out):continue
        out.append(b)
    return [dict(id=f'B{i:04}',box=list(b),kind='blue_edge_cue',confirmed=False) for i,b in enumerate(sorted(out,key=lambda a:(a[1],a[0]))[:300],1)]
