"""V34: experimental foreground rectangles for isolated packages on uniform backgrounds.
No blue-card assumption, no physical count, no trained detector.
"""
import argparse,io,json
from collections import deque
from statistics import median
from PIL import Image,ImageDraw,ImageOps
from .workflow import read_input,digest
from .evidence import FLAGS
from .transfer import write_new

def propose(blob):
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:raise ValueError('Image too large')
        src.load();im=ImageOps.exif_transpose(src).convert('RGB')
    w0,h0=im.size
    im.thumbnail((400,400));w,h=im.size
    if min(w,h)<50:raise ValueError('Image too small')
    px=list(im.get_flattened_data() if hasattr(im,"get_flattened_data") else im.getdata());border=[px[x] for x in range(w)]+[px[(h-1)*w+x] for x in range(w)]+[px[y*w] for y in range(h)]+[px[y*w+w-1] for y in range(h)]
    bg=tuple(median(p[c] for p in border) for c in range(3))
    dist=lambda p:max(abs(p[c]-bg[c]) for c in range(3))
    out={'schema':'jarvis-package-proposals-v34','source_sha256':digest(blob),'width':w0,'height':h0,'region_kind':'package_proposal','method':'isolated_foreground_rectangles','regions':[],'rejected':{},'status':'experimental',**FLAGS}
    if sum(dist(p)<=24 for p in border)/len(border)<.92:
        out['status']='abstain_nonuniform_background';return out
    mask=bytearray(dist(p)>42 for p in px);candidates=[];reject={}
    def skip(reason):reject[reason]=reject.get(reason,0)+1
    for start in range(w*h):
        if not mask[start]:continue
        mask[start]=0;q=deque([start]);n=0;l=w;t=h;r=b=0
        while q:
            j=q.popleft();x=j%w;y=j//w;n+=1;l=min(l,x);r=max(r,x+1);t=min(t,y);b=max(b,y+1)
            for k in ((j-1 if x else -1),(j+1 if x+1<w else -1),(j-w if y else -1),(j+w if y+1<h else -1)):
                if k>=0 and mask[k]:mask[k]=0;q.append(k)
        bw,bh=r-l,b-t;fraction=bw*bh/(w*h)
        if fraction<.012:skip('small');continue
        if min(l,t,w-r,h-b)<2:skip('touches_border');continue
        if fraction>.55 or not .36<=bw/bh<=.88:skip('shape_or_overlap');continue
        fill=n/(bw*bh)
        if fill<.70:skip('sparse');continue
        candidates.append({'box':[l/w,t/h,r/w,b/h],'foreground_fill':round(fill,4),'confirmed':False})
    out['rejected']=reject
    out['regions']=[dict(id=f'P{i:04d}',**a) for i,a in enumerate(sorted(candidates,key=lambda a:(a['box'][1],a['box'][0])),1)]
    if not out['regions']:out['status']='abstain_no_isolated_rectangles'
    return out

def overlay(blob,result):
    if digest(blob)!=result['source_sha256']:raise ValueError('Different source')
    with Image.open(io.BytesIO(blob)) as src:im=ImageOps.exif_transpose(src).convert('RGB')
    im.thumbnail((1200,1200));d=ImageDraw.Draw(im)
    for a in result['regions']:
        l,t,r,b=a['box']; xy=(int(l*im.width),int(t*im.height),int(r*im.width)-1,int(b*im.height)-1);d.rectangle(xy,outline='#ffdd00',width=3);d.text((xy[0]+3,xy[1]+3),a['id'],fill='white',stroke_width=2,stroke_fill='black')
    f=io.BytesIO();im.save(f,'PNG');return f.getvalue()

def to_review_regions(result):
    # Explicitly only proposed regions for OCR replay, not an accepted inventory.
    if result.get('region_kind')!='package_proposal':raise ValueError('Expected package proposals')
    return {'source_sha256':result['source_sha256'],'regions':[{'id':r['id'],'box':r['box']} for r in result['regions']]}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('photo');p.add_argument('--out',required=True);p.add_argument('--overlay');p.add_argument('--regions');a=p.parse_args();blob=read_input(a.photo);r=propose(blob);write_new(a.out,r)
    if a.overlay:
        with open(a.overlay,'xb') as f:f.write(overlay(blob,r))
    if a.regions:write_new(a.regions,to_review_regions(r))
if __name__=='__main__':main()
