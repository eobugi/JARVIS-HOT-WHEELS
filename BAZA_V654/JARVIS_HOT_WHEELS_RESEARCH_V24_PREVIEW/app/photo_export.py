"""Local offer image export; preserve originals and damage, no background removal."""
import io,json,zipfile,re
from hashlib import sha256
from pathlib import Path
from .intake import image_type

def prepare(catalog,photo_dir,skus):
    if not 1<=len(skus)<=40 or len(set(skus))!=len(skus):raise ValueError('1 do 40 unikalnych SKU')
    try:from PIL import Image,ImageOps
    except ImportError:raise ValueError('Wymagane istniejące Pillow; bez instalacji') from None
    root=Path(photo_dir).resolve();out=io.BytesIO(); records=[]; budget=0
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for idx,sku in enumerate(skus,1):
            car=catalog.get(sku)
            if not car.photos:raise ValueError('Brak zdjęć: '+sku)
            for i,filename in enumerate(car.photos,1):
                p=Path(filename)
                if p.parent!=root or p.is_symlink() or not p.is_file() or not re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',p.name) or not 0<p.stat().st_size<=12*1024*1024:raise ValueError('Nieprawidłowe zdjęcie katalogu')
                budget+=p.stat().st_size
                if budget>60*1024*1024:raise ValueError('Limit partii 60 MiB')
                blob=p.read_bytes(); digest=sha256(blob).hexdigest()
                if digest!=p.stem:raise ValueError('Niezgodny oryginał')
                image_type(blob)
                try:
                    with Image.open(io.BytesIO(blob)) as im:
                        if im.width*im.height>24_000_000 or min(im.size)<32 or getattr(im,'n_frames',1)!=1:raise ValueError('Nieobsługiwany obraz')
                        im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1600,1600),Image.Resampling.LANCZOS)
                        # Re-encode without EXIF and preserve the entire frame.
                        jpeg=io.BytesIO();im.save(jpeg,'JPEG',quality=92);data=jpeg.getvalue();size=im.size
                except (OSError,Image.DecompressionBombError):raise ValueError('Nie można odczytać zdjęcia') from None
                name=f'item_{idx:03d}/photo_{i:02d}.jpg';z.writestr(name,data)
                records.append(dict(sku=sku,file=name,original_sha256=digest,export_sha256=sha256(data).hexdigest(),width=size[0],height=size[1],review_required=True))
        z.writestr('manifest.json',json.dumps(dict(kind='LOCAL_REVIEW_NOT_UPLOAD',photos=records),ensure_ascii=False,indent=2))
    return out.getvalue()
