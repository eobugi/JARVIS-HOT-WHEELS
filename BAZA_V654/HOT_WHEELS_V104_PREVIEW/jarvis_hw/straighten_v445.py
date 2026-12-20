"""Find in-plane skew from horizontal transitions in the blue header."""
from PIL import Image

def straighten(card):
    small=card.convert('RGB').resize((80,80))
    mask=Image.new('L',small.size)
    mask.putdata([255 if b>r+45 and b>g+18 and g>r+12 else 0
                  for r,g,b in (small.getpixel((x,y)) for y in range(80) for x in range(80))])
    def score(angle):
        m=mask.rotate(angle,resample=Image.Resampling.BILINEAR)
        rows=[sum(m.crop((12,y,68,y+1)).tobytes())/14280 for y in range(40)]
        return sum((rows[y]-rows[y+2])**2 for y in range(38))
    scores={i:score(i) for i in range(-24,25,2)}
    best=max(scores,key=lambda a:scores[a]-.003*abs(a))
    if scores[best]<.2 or scores[best]-scores[0]<.14:best=0
    return card.rotate(best,resample=Image.Resampling.BICUBIC,fillcolor='white'),best
