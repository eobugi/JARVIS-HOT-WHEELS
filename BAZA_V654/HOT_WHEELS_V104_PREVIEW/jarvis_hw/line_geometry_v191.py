"""Project single-line crop OCR back to source coordinates; retain correlated transform provenance."""
from .line_ocr_v190 import load_result
from .workflow import digest
from .transfer import encoded
from .evidence import box_valid,FLAGS


def project(box,rect,width,height):
    if not box_valid(box):raise ValueError('Invalid crop line geometry')
    l,t,r,b=rect
    if not (0<=l<r<=width and 0<=t<b<=height):raise ValueError('Invalid crop bounds')
    return [(l+box[0]*(r-l))/width,(t+box[1]*(b-t))/height,(l+box[2]*(r-l))/width,(t+box[3]*(b-t))/height]


def map_lines(blob,report,folder,out):
    b,meta,rows=load_result(blob,report,folder,out);regions={r['id']:r for r in b['plan']['selected']};mapped=[]
    for f,row in zip(b['files'],rows):
        for i,line in enumerate(row['lines'],1):
            mapped.append(dict(id=f['file']+':'+str(i),region=f['region'],mode=f['mode'],text=line['text'],confidence=line['confidence'],box=project(line['box'],regions[f['region']]['source_rect'],report['width'],report['height'])))
    return dict(schema='jarvis-crop-lines-v186',source_sha256=digest(blob),bundle_sha256=digest(encoded(b)),ocr_metadata_sha256=digest(encoded(meta)),selected_regions=list(regions),lines=mapped,correlated_modes=True,automatic_promotion=False,**FLAGS)
