"""Detect a bright contrasting panel beside a warm graphic, without reading digits."""
from PIL import ImageFilter
def badge(im):
    im=im.convert('RGB').resize((48,20)).filter(ImageFilter.MedianFilter(3))
    warm=set()
    bright=set()
    for y in range(3,17):
        for x in range(11,37):
            r,g,b=im.getpixel((x,y))
            if r-b>36 and g-b>21 and r>80:warm.add((x,y))
            if min(r,g,b)>82 and max(r,g,b)-min(r,g,b)<37:bright.add((x,y))
    adjacent=sum(any((x+d,y) in bright for d in (-5,-4,-3,3,4,5)) for x,y in warm)
    return 10<=len(warm)<=127 and len(bright)>=9 and adjacent>=6
