"""Conservative handling of native OCR bounds, without relaxing global validation."""
from math import isfinite
from .evidence import box_valid

# Policy, not a measured Vision error: at most 0.5% outside and 90% area retained.
MAX_OVERFLOW = .005
MIN_RETAINED = .90

def normalize(box):
    if not isinstance(box,(list,tuple)) or len(box)!=4 or any(type(x) not in (int,float) or not isfinite(x) for x in box):
        return None,'invalid_shape_or_number'
    l,t,r,b=box
    if l>=r or t>=b:return None,'nonpositive_area'
    if box_valid(box):return list(box),'unchanged'
    if min(box)<-MAX_OVERFLOW or max(box)>1+MAX_OVERFLOW:return None,'outside_tolerance'
    fixed=[max(0,min(1,x)) for x in box]
    if not box_valid(fixed):return None,'outside_image'
    if ((fixed[2]-fixed[0])/(r-l))*((fixed[3]-fixed[1])/(b-t))<MIN_RETAINED:return None,'excessive_area_loss'
    return fixed,'clipped'
