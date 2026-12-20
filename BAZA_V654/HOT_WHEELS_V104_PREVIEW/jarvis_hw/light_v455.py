"""Luminance normalization without independent channel stretching."""
from PIL import ImageOps,ImageFilter

def normalize(image):
    small=image.convert('RGB').resize((64,24)).filter(ImageFilter.MedianFilter(3))
    y,u,v=small.convert('YCbCr').split()
    if y.getextrema()[1]-y.getextrema()[0]>18:
        from PIL import Image
        y=Image.blend(y,ImageOps.autocontrast(y,cutoff=3),.75)
        return Image.merge('YCbCr',(y,u,v)).convert('RGB')
    return small
