"""Scan every location by accumulating descriptor errors in Pillow."""
from PIL import Image,ImageChops,ImageFilter
from .windows_v460 import contrast,pyramid

def surface(small,detail,ref):
    w,h=small.size
    target=ref.resize((24,10))
    edges=contrast(target)
    size=(w-23,h-9)
    total=Image.new('I',size)
    from PIL import ImageMath
    add=getattr(ImageMath,'lambda_eval',None)
    for plane,model,weight in [(detail,edges,3)]+[(small.getchannel(k),target.getchannel(k),1) for k in range(3)]:
        for y in range(1,10,2):
            for x in range(2,24,3):
                patch=plane.crop((x,y,x+size[0],y+size[1]))
                level=model.getpixel((x,y))
                if weight==3:
                    # Reward corresponding edges, not flat low-error background.
                    err=patch.point([max(0,min(255,60+3*abs(i-level)-2*abs(i-128)-abs(level-128))) for i in range(256)])
                else:
                    err=patch.point([min(65,abs(i-level)) for i in range(256)])
                if add:
                    total=add(lambda a:a['t']+a['e'],t=total,e=err.convert('I'))
                else:
                    total=ImageMath.eval('t+e',t=total,e=err.convert('I'))
    return total

def locate(im,refs):
    candidates=[]
    for small,detail,sx,sy in pyramid(im.convert('RGB')):
        for name,ref in refs:
            scores=surface(small,detail,ref)
            for _ in range(5):
                low=scores.getextrema()[0]
                if low>=240*39:break
                import array
                y,x=divmod(array.array('i',scores.tobytes()).index(low),scores.width)
                box=(round(x*sx),round(y*sy),round((x+24)*sx),round((y+10)*sy))
                candidates.append(dict(scale=small.width,error=low/240-10,box=box,variant=name))
                scores.paste(99999,(max(0,x-10),max(0,y-4),min(scores.width,x+11),min(scores.height,y+5)))
    return candidates
