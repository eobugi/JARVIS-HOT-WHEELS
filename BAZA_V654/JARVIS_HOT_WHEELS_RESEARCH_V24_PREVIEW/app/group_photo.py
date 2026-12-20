"""Local, manually described rows of cards. Cropping is not object detection."""
from hashlib import sha256
from pathlib import Path
import io,re
from .intake import image_type


def open_photo(blob):
    if not isinstance(blob,bytes) or not 0<len(blob)<=12*1024*1024:raise ValueError('Zdjęcie maks. 12 MiB')
    image_type(blob)
    try:from PIL import Image,ImageOps
    except ImportError:raise ValueError('Wymagany już zainstalowany Pillow; niczego nie instaluję') from None
    try:
        with Image.open(io.BytesIO(blob)) as im:
            if im.width*im.height>24_000_000 or min(im.size)<64 or getattr(im,'n_frames',1)!=1:raise ValueError('Nieprawidłowy rozmiar lub animacja')
            return ImageOps.exif_transpose(im).convert('RGB')
    except (OSError,Image.DecompressionBombError):raise ValueError('Nie można odczytać obrazu') from None


def layout(text,w,h):
    """One row per line: count; left; top; right; bottom, coordinates 0..1000."""
    if not isinstance(text,str) or len(text)>2000:raise ValueError('Nieprawidłowy układ')
    if text.lstrip().startswith('box;'):
        lines=[v.strip() for v in text.splitlines() if v.strip()]
        if not 1<=len(lines)<=40:raise ValueError('1 do 40 kart')
        out=[]
        for i,line in enumerate(lines,1):
            parts=line.split(';')
            if len(parts)!=5 or parts[0]!='box' or any(not re.fullmatch(r'\d{1,4}',v.strip()) for v in parts[1:]):raise ValueError('Format box;lewo;góra;prawo;dół')
            l,t,r,b=map(int,parts[1:]);box=[l*w//1000,t*h//1000,r*w//1000,b*h//1000]
            if not (0<=l<r<=1000 and 0<=t<b<=1000) or min(box[2]-box[0],box[3]-box[1])<48:raise ValueError('Nieprawidłowa karta')
            if any(min(box[2],q['box'][2])>max(box[0],q['box'][0]) and min(box[3],q['box'][3])>max(box[1],q['box'][1]) for q in out):raise ValueError('Karty nachodzą na siebie')
            out.append(dict(id=f'R01C{i:02d}',box=box))
        return out
    # Simple centered row proposal for evenly spaced cards; user checks the result.
    if re.fullmatch(r'\s*\d{1,2}(?:\s*,\s*\d{1,2}){0,9}\s*',text):
        counts=[int(x) for x in text.split(',')];wide=max(counts)
        if not 1<=min(counts)<=wide<=20 or sum(counts)>40:raise ValueError('1 do 40 kart, maks. 20 w rzędzie')
        lines=[]
        for i,n in enumerate(counts):
            width=n*1000//wide;left=(1000-width)//2
            lines.append(f'{n};{left};{1000*i//len(counts)};{left+width};{1000*(i+1)//len(counts)}')
    else:lines=[x.strip() for x in text.splitlines() if x.strip()]
    if not 1<=len(lines)<=10:raise ValueError('1 do 10 rzędów')
    out=[]; previous=0
    for row,line in enumerate(lines,1):
        parts=line.split(';')
        if len(parts)!=5 or any(not re.fullmatch(r'\d{1,4}',v.strip()) for v in parts):raise ValueError('Format: liczba;lewo;góra;prawo;dół (0..1000)')
        n,l,t,r,b=map(int,parts)
        if not (1<=n<=20 and 0<=l<r<=1000 and previous<=t<b<=1000):raise ValueError('Zakresy rzędów nakładają się lub są poza zdjęciem')
        previous=b
        for i in range(n):
            x0=(l*n+(r-l)*i)*w//(1000*n);x1=(l*n+(r-l)*(i+1))*w//(1000*n);y0=t*h//1000;y1=b*h//1000
            if min(x1-x0,y1-y0)<48:raise ValueError('Za mały wycinek, minimum 48 px')
            out.append(dict(id=f'R{row:02d}C{i+1:02d}',box=[x0,y0,x1,y1]))
    if len(out)>40:raise ValueError('Maks. 40 wycinków na zdjęcie')
    return out


def split(blob,rows):
    im=open_photo(blob);regions=layout(rows,*im.size);result=[]
    for r in regions:
        crop=im.crop(tuple(r['box']));buffer=io.BytesIO();crop.save(buffer,'PNG');data=buffer.getvalue()
        if len(data)>12*1024*1024:raise ValueError('Za duży wycinek')
        result.append((dict(r,file=r['id']+'.png',sha256=sha256(data).hexdigest()),data))
    if sum(len(b) for _,b in result)>48*1024*1024:raise ValueError('Wycinki przekraczają 48 MiB')
    return dict(schema='jarvis-group-photo-v1',source_sha256=sha256(blob).hexdigest(),width=im.width,height=im.height,layout=rows,regions=[r for r,_ in result],physical_count_confirmed=False),result
