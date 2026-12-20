"""Bounded upward crop alternatives, without ground truth."""
def alternatives(box,size):
    x,y,r,t=map(int,box); w,h=size
    if not (0<=x<r<=w and 0<=y<t<=h):raise ValueError('Invalid crop')
    height=t-y
    return list(dict.fromkeys([(x,y,r,t)]+[(x,y-d,r,t-d) for d in (round(height/8),round(height/4)) if 0<d<=y]))
