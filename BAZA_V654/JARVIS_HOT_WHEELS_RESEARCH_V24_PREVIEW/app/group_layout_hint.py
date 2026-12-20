"""Conservative short-card grid heuristic, no object or physical-unit detection."""
from .group_photo import open_photo,layout
from hashlib import sha256
import io


def propose(blob):
    im=open_photo(blob); small=im.copy();small.thumbnail((400,400));w,h=small.size
    if min(w,h)<64:raise ValueError('Zdjęcie za wąskie dla propozycji')
    mask=[[b>1.35*r and b>1.08*g and b>90 for r,g,b in (small.getpixel((x,y)) for x in range(w))] for y in range(h)]
    p=[sum(row)/w for row in mask];smooth=[sum(p[max(0,y-2):y+3])/len(p[max(0,y-2):y+3]) for y in range(h)]
    peaks=[i for i,v in enumerate(smooth) if v>=.28];clusters=[]
    for i in peaks:
        if not clusters or i-clusters[-1][-1]>max(5,int(h*.12)):clusters.append([])
        clusters[-1].append(i)
    if not 1<=len(clusters)<=8:raise ValueError('Brak wiarygodnej propozycji rzędów; podaj układ ręcznie')
    starts=[]
    for c in clusters:
        y=c[0]
        while y>0 and smooth[y-1]>=.065 and c[0]-y<h*.12:y-=1
        starts.append(max(0,y-2)+(round(h*.022) if starts else 0))
    # The upper blue strip gives horizontal extent; bottom edge remains an approximation.
    lines=[]
    for i,t in enumerate(starts):
        b=starts[i+1] if i+1<len(starts) else h
        rh=b-t
        reference=rh
        if i==len(starts)-1 and i:
            previous=t-starts[i-1]
            if .8<=rh/previous<=1.35:
                reference=min(rh,previous*1.07);b=min(b,t+round(previous*1.15))
        if rh<35:raise ValueError('Niepewny odstęp rzędów; użyj ręcznego układu')
        end=min(b,t+max(8,int(rh*.43)));cols=[sum(mask[y][x] for y in range(t,end))/(end-t) for x in range(w)]
        xs=[x for x,v in enumerate(cols) if v>=.12]
        if not xs:raise ValueError('Brak widocznych nagłówków w rzędzie')
        l=max(0,min(xs)-3);r=min(w,max(xs)+4);ratio=(r-l)/reference;n=round(ratio)
        if not 1<=n<=12 or abs(ratio-n)>.42:raise ValueError('Niepewna liczba krótkich kart; użyj ręcznego układu')
        lines.append(f'{n};{l*1000//w};{t*1000//h};{r*1000//w};{b*1000//h}')
    text='\n'.join(lines);regions=layout(text,*im.size)
    return dict(layout=text,regions=len(regions),source_sha256=sha256(blob).hexdigest(),confirmed=False,method='blue_short_card_grid_v1')


def preview(blob,text):
    from PIL import ImageDraw
    im=open_photo(blob);regions=layout(text,*im.size);w,h=im.size;im.thumbnail((1000,800));d=ImageDraw.Draw(im)
    for r in regions:
        x,y,a,b=r['box'];box=(x*im.width//w,y*im.height//h,a*im.width//w-1,b*im.height//h-1)
        d.rectangle(box,outline='#ffdd00',width=3);d.rectangle((box[0],box[1],box[0]+66,box[1]+18),fill='#182538');d.text((box[0]+3,box[1]+3),r['id'],fill='white')
    f=io.BytesIO();im.save(f,'PNG');return f.getvalue()
