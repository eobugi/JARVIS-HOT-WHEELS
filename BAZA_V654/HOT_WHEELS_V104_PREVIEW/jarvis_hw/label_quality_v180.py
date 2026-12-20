"""Measure local image information at saved OCR regions, not recognition confidence."""
import io, math
from PIL import Image, ImageOps
from .evidence import FLAGS, box_valid
from .geometry import checked
from .workflow import digest
from .transfer import encoded


def load(blob, report):
    if report.get('source_sha256') != digest(blob) or any(report.get(k) is not False for k in FLAGS):
        raise ValueError('Photo/report mismatch')
    if report.get('schema') != 'jarvis-candidate-audit-v1':
        raise ValueError('Unsupported report')
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height > 24_000_000 or getattr(src,'n_frames',1)!=1: raise ValueError('Unsupported image')
        im=ImageOps.exif_transpose(src).convert('RGB')
    if im.size!=(report.get('width'),report.get('height')):raise ValueError('Wrong dimensions')
    checked(report['rows'])
    return im


def rect(box, w, h, padding=0):
    if not box_valid(box):raise ValueError('Invalid box')
    l,t,r,b=box; dx=(r-l)*padding; dy=(b-t)*padding
    return [max(0,math.floor((l-dx)*w)),max(0,math.floor((t-dy)*h)),min(w,math.ceil((r+dx)*w)),min(h,math.ceil((b+dy)*h))]


def measure(im):
    g=im.convert('L'); w,h=g.size
    hist=g.histogram(); total=w*h
    def quantile(p):
        acc=0
        for i,n in enumerate(hist):
            acc+=n
            if acc>=max(1,math.ceil(total*p)):return i
        return 255
    lo,hi=quantile(.05),quantile(.95)
    # Spatial difference is an information proxy, not a calibrated blur score.
    a=g.copy();a.thumbnail((256,256));p=a.load();W,H=a.size
    grad=sum(abs(p[x,y]-p[x-1,y]) for y in range(H) for x in range(1,W))+sum(abs(p[x,y]-p[x,y-1]) for y in range(1,H) for x in range(W))
    denom=(W-1)*H+(H-1)*W
    flags=[]
    if min(w,h)<12:flags.append('small_source_region')
    if hi-lo<45:flags.append('low_luminance_range')
    if (grad/denom if denom else 0)<5:flags.append('low_local_gradient')
    clipped=(sum(hist[:5])+sum(hist[251:]))/total
    if clipped>.40:flags.append('many_extreme_pixels')
    return dict(width=w,height=h,p05=lo,p95=hi,luminance_range=hi-lo,mean_gradient=round(grad/denom,4) if denom else 0,extreme_fraction=round(clipped,4),flags=flags)


def audit(blob,report):
    im=load(blob,report);rows=[]
    for r in report['rows']:
        coords=rect(r['box'],*im.size)
        rows.append(dict(id=r['id'],rect=coords,box=r['box'],status=r['status'],candidate_count=len(r['candidates']),quality=measure(im.crop(coords))))
    return dict(schema='jarvis-label-quality-v180',source_sha256=digest(blob),report_sha256=digest(encoded(report)),rows=rows,heuristic=True,recognition_measured=False,**FLAGS)
