"""Shadow lift with bounded gain and retained highlights."""
from PIL import Image,ImageStat
def lift(im):
    y,u,v=im.convert('YCbCr').split()
    mean=ImageStat.Stat(y).mean[0]
    if mean>=95:return im,False
    power=max(.58,mean/95)
    y=y.point([round(255*(n/255)**power) for n in range(256)])
    return Image.merge('YCbCr',(y,u,v)).convert('RGB'),True
