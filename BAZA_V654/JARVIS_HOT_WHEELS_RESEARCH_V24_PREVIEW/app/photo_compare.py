"""EBAY57: local visual comparison, optional preinstalled Pillow. No image download or confirmation."""
import io
from hashlib import sha256
from .intake import image_type

def descriptor(blob):
    if not isinstance(blob,bytes) or not 0<len(blob)<=12*1024*1024:raise ValueError('Zdjęcie maks. 12 MiB')
    image_type(blob)
    try:from PIL import Image,ImageOps
    except ImportError:raise ValueError('Porównanie wymaga już zainstalowanego Pillow. Niczego nie instaluję.') from None
    try:
        with Image.open(io.BytesIO(blob)) as im:
            if im.width*im.height>24_000_000 or min(im.size)<32 or getattr(im,'n_frames',1)!=1:raise ValueError('Rozmiar lub animacja zdjęcia')
            im=ImageOps.exif_transpose(im).convert('RGB')
            # Keep full card and approximate layout, not an embedding of the casting.
            small=im.resize((24,32),Image.Resampling.LANCZOS)
            gray=small.convert('L').resize((9,8),Image.Resampling.LANCZOS)
            a=list(gray.get_flattened_data() if hasattr(gray,"get_flattened_data") else gray.getdata()); bits=tuple(a[y*9+x]>a[y*9+x+1] for y in range(8) for x in range(8))
            return sha256(blob).hexdigest(),bits,tuple(small.get_flattened_data() if hasattr(small,"get_flattened_data") else small.getdata())
    except (OSError,Image.DecompressionBombError):raise ValueError('Nie można odczytać obrazu') from None

def compare(a,b):
    h1,x,p=descriptor(a);h2,y,q=descriptor(b)
    return dict(exact_bytes=h1==h2,layout_distance=sum(i!=j for i,j in zip(x,y)),rgb_distance=round(sum(abs(i-j) for u,v in zip(p,q) for i,j in zip(u,v))/(len(p)*3*255),4),automatic_approval=False)

def rank(blob,refs):
    if not 1<=len(refs)<=40:raise ValueError('1 do 40 zdjęć porównawczych')
    return sorted([dict(label=label,**compare(blob,b)) for label,b in refs],key=lambda r:(not r['exact_bytes'],r['rgb_distance'],r['layout_distance'],r['label']))
