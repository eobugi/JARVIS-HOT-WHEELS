"""Texture distribution heuristic; not a calibrated probability."""
from PIL import ImageStat

def quality(im):
    p=im.convert('L').resize((48,24))
    rows=[ImageStat.Stat(p.crop((4,i,44,i+1))).stddev[0] for i in range(24)]
    middle=sum(rows[4:20])/16
    edge=sum(rows[:3]+rows[-3:])/6
    return max(0.,min(1.,(middle-.45*edge)/64))
