"""Rebuild local provisional reference set from V314 originals and hand inspected boxes."""
import hashlib,json,io
from pathlib import Path
from PIL import Image
def sha(data):return hashlib.sha256(data).hexdigest()

def extract(root,photos):
    root=Path(root)
    report=json.loads((root/'checkpoints/v310_314/real/report.json').read_text())
    layout=json.loads((Path(__file__).with_name('boxes450.json')).read_text())
    for i,boxes in layout.items():
        src=report['photos'][int(i)-1]
        data=(Path(photos)/Path(src['name']).name).read_bytes()
        if sha(data)!=src['sha256']:raise ValueError('Photo mismatch')
        im=Image.open(io.BytesIO(data)).convert('RGB')
        for label,box in boxes.items():
            x,y,r,t=box
            if not (0<=x<r<=im.width and 0<=y<t<=im.height):raise ValueError('Invalid box')
            buf=io.BytesIO()
            im.crop(box).save(buf,'PNG')
            raw=buf.getvalue()
            yield dict(image=raw,sha256=sha(raw),source='V314 photo '+i,parent_sha256=src['sha256'],
                       variant=report['manual'][int(label)-1]['reference'],reviewed=False,box=box)
