"""Provenance-bound crop packet; untrusted ZIP read without filesystem extraction."""
from hashlib import sha256
from zipfile import ZipFile,ZIP_DEFLATED,BadZipFile
import io,json
from .group_photo import split
from .intake import image_type


def build(blob,rows):
    manifest,parts=split(blob,rows);manifest['source_file']='source'+image_type(blob)
    buf=io.BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        z.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2));z.writestr(manifest['source_file'],blob)
        for r,data in parts:z.writestr(r['file'],data)
    return buf.getvalue()


def read(blob):
    if not isinstance(blob,bytes) or not 0<len(blob)<=60*1024*1024:raise ValueError('Paczka maks. 60 MiB')
    try:
        with ZipFile(io.BytesIO(blob)) as z:
            entries=z.infolist();names=[i.filename for i in entries]
            if len(names)!=len(set(names)) or len(names)>42 or sum(i.file_size for i in entries)>64*1024*1024 or any(i.file_size>12*1024*1024 or i.flag_bits&1 for i in entries):raise ValueError('Nieprawidłowa paczka zdjęć')
            m=json.loads(z.read('manifest.json'))
            if not isinstance(m,dict) or m.get('schema')!='jarvis-group-photo-v1' or m.get('source_file') not in ('source.jpg','source.png','source.webp'):raise ValueError('Nieprawidłowy manifest zdjęcia')
            source=z.read(m['source_file']);expected,parts=split(source,m['layout']);expected['source_file']=m['source_file']
            if m!=expected or set(names)!={'manifest.json',m['source_file'],*(r['file'] for r,_ in parts)}:raise ValueError('Niezgodny układ lub manifest')
            # Re-encode verification also detects any replaced crop; no trust in manifest alone.
            # Pillow encoder version may differ across machines; fail closed and regenerate locally.
            if any(z.read(r['file'])!=data for r,data in parts):raise ValueError('Niezgodny wycinek lub inna wersja kodera; utwórz paczkę lokalnie')
            return m,parts
    except (BadZipFile,KeyError,TypeError,UnicodeError,RuntimeError,NotImplementedError,OverflowError) as e:raise ValueError('Nieczytelna paczka zdjęcia') from e
