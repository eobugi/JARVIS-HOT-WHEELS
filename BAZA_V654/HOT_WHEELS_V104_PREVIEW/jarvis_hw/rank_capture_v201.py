"""Replay existing ranking pipelines on OCR observations, without reference labels."""
from .evidence import FLAGS,validate_observations
from .replay_v46 import run
from .study_capture_v197 import load
from .workflow import digest
from .transfer import encoded

def rank_lines(photo_hash,size,lines,catalog):
    scan=dict(schema='jarvis-label-scan-v1',source_sha256=photo_hash,width=size[0],height=size[1],observations=lines,**FLAGS)
    validate_observations(scan)
    cat,base,_,rescue=run(scan,catalog)
    return cat,{'baseline':base,'rescue':rescue}

def replay_capture(sealed,seal_hash,index,engine,capture_dir,catalog):
    if digest(encoded(sealed))!=seal_hash:raise ValueError('Seal mismatch')
    if type(index) is not int or not 0<=index<len(sealed['photos']):raise ValueError('Index out of range')
    meta,lines=load(sealed,seal_hash,index,engine,capture_dir)
    if meta['mode']=='fixture' and sealed['kind']!='synthetic':raise ValueError('Fixture is not independent evidence')
    row=sealed['photos'][index]
    cat,reports=rank_lines(row['photo_sha256'],row['size'],lines,catalog)
    return meta,cat,reports
