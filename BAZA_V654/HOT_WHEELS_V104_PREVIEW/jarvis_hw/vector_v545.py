"""Optional vectorized exact distance; signed arithmetic prevents uint8 wrap."""
from dataclasses import dataclass
from . import workspace_v570 as workspace
try:
    import numpy as np
except ImportError:
    np = None
@dataclass(frozen=True)
class Bank:
    pixels: object
    metadata: tuple
    original: tuple

def prepare(rows):
    if np is None or not rows or any(im.mode!='L' or im.size!=(26,8) for im,*_ in rows):
        return rows
    pixels=np.empty((len(rows),208),dtype=np.int16)
    for i,(im,*_) in enumerate(rows):
        pixels[i]=np.asarray(im,dtype=np.int16).ravel()
    pixels.setflags(write=False)
    return Bank(pixels,tuple((f,x,y) for _,f,x,y in rows),tuple(rows))

def fit(q,bank):
    query=np.asarray(q.crop((3,2,29,10)),dtype=np.int16).ravel()
    state=workspace.active()
    sums=(workspace.sums(np,bank.pixels,query,state) if state is not None else
          np.abs(bank.pixels-query).sum(axis=1))
    cost,f,x,y=min((int(s)/208+1.6*(abs(x)+abs(y))+f,f,x,y) for s,(f,x,y) in zip(sums,bank.metadata))
    return dict(score=max(0,1-cost/100),mirror=bool(f),dx=x,dy=y)
