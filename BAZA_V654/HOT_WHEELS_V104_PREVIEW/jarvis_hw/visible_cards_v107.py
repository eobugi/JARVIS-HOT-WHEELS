"""Experimental visible card segments anchored on OCR lines, not full physical packages."""
import io
from PIL import Image,ImageOps,ImageDraw
from .workflow import digest
from .evidence import FLAGS,box_valid


def propose(blob,report):
    if report['source_sha256']!=digest(blob) or any(report.get(k) is not False for k in FLAGS):raise ValueError('Unsafe source')
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:raise ValueError('Unsupported image')
        im=ImageOps.exif_transpose(src).convert('L')
    if im.size!=(report['width'],report['height']):raise ValueError('Dimension mismatch')
    im.thumbnail((1000,1000));w,h=im.size;p=im.load();regions=[];rejected=[]
    def edge_y(y,l,r):return sum(abs(p[x,y-1]-p[x,y+1]) for x in range(l,r,2))/max(1,len(range(l,r,2)))
    def edge_x(x,t,b):return sum(abs(p[x-1,y]-p[x+1,y]) for y in range(t,b,2))/max(1,len(range(t,b,2)))
    def peak(values):return max(values,key=lambda a:(a[0],-a[1]),default=(0,None))
    for row in report['rows']:
        b=row['box'];ident=row['id']
        if not box_valid(b):raise ValueError('Invalid anchor')
        l,t,r,d=[round(a*v) for a,v in zip(b,(w,h,w,h))];lh=max(3,d-t);lw=r-l
        if lw<2*lh or lw<12 or lh>h*.055:rejected.append(dict(anchor=ident,reason='shape'));continue
        # All proposed boundaries require a pixel gradient; no presumed card width or count.
        bottom=peak((edge_y(y,max(1,l),min(w-1,r)),y) for y in range(max(1,d+1),min(h-1,d+3*lh+1)))
        if bottom[0]<10:rejected.append(dict(anchor=ident,reason='no_bottom_edge'));continue
        by=bottom[1];top=peak((edge_y(y,max(1,l),min(w-1,r)),y) for y in range(max(1,t-14*lh),max(1,t-3*lh)))
        if top[0]<10:rejected.append(dict(anchor=ident,reason='no_top_edge'));continue
        ty=top[1]
        left=peak((edge_x(x,ty,by),x) for x in range(max(1,l-max(lw,8*lh)),max(1,l-1)))
        right=peak((edge_x(x,ty,by),x) for x in range(max(1,r+1),min(w-1,r+max(lw,8*lh))))
        if min(left[0],right[0])<10:rejected.append(dict(anchor=ident,reason='no_side_edges'));continue
        lx,rx=left[1],right[1];bw,bh=rx-lx,by-ty
        if not 0.65<=bw/bh<=5 or bw*bh>w*h*.25:rejected.append(dict(anchor=ident,reason='implausible_segment'));continue
        candidate=[lx/w,ty/h,rx/w,by/h];score=round(min(bottom[0],top[0],left[0],right[0]),3)
        regions.append(dict(anchor=ident,box=candidate,edge_support=score,confirmed=False))
    # Reject mutually overlapping proposals rather than arbitrarily assigning two labels to a card.
    def overlap(a,b):
        l,t,r,d=a; L,T,R,D=b
        area=max(0,min(r,R)-max(l,L))*max(0,min(d,D)-max(t,T))
        return area/min((r-l)*(d-t),(R-L)*(D-T))
    conflict={a['anchor'] for i,a in enumerate(regions) for j,b in enumerate(regions) if i!=j and overlap(a['box'],b['box'])>.15}
    accepted=[]
    for a in regions:
        if a['anchor'] in conflict:rejected.append(dict(anchor=a['anchor'],reason='overlapping_proposal'))
        else:accepted.append(dict(id=f'P{len(accepted)+1:04d}',**a))
    return dict(schema='jarvis-visible-segments-v107',source_sha256=digest(blob),region_kind='visible_segment_proposal',regions=accepted,rejected=rejected,anchor_count=len(report['rows']),physical_count=None,independence_verified=False,**FLAGS)

def overlay(blob,result):
    if result['source_sha256']!=digest(blob):raise ValueError('Different photo')
    with Image.open(io.BytesIO(blob)) as src:im=ImageOps.exif_transpose(src).convert('RGB')
    im.thumbnail((1400,1400));draw=ImageDraw.Draw(im)
    for r in result['regions']:
        l,t,rr,b=[round(x*s) for x,s in zip(r['box'],(im.width,im.height,im.width,im.height))];draw.rectangle((l,t,rr,b),outline='yellow',width=3);draw.text((l+2,t+2),r['id']+' '+r['anchor'],fill='white',stroke_width=2,stroke_fill='black')
    out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()
