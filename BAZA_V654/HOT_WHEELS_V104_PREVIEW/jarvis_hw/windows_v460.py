"""Dense local contrast normalization at multiple object widths."""
from PIL import Image,ImageChops,ImageFilter,ImageOps

def contrast(im):
    gray=ImageOps.grayscale(im)
    blur=gray.filter(ImageFilter.BoxBlur(2))
    return ImageChops.subtract(gray,blur,1,128)

def pyramid(im):
    if im.width*im.height>24000000 or im.height>4*im.width:raise ValueError('Size')
    for count in (2.6,3.2,3.9,4.8,5.9,7.2):
        width=round(24*count)
        height=round(im.height*width/im.width)
        if height<10 or width>im.width:continue
        small=im.resize((width,height))
        yield small,contrast(small),im.width/width,im.height/height
