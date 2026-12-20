"""Move a crop toward a supported band of horizontal texture."""
from PIL import ImageStat
def center(im,box):
    x,y,r,t=box
    h=t-y
    def merit(d):
        if y+d<0 or t+d>im.height:return -1
        patch=im.crop((x,y+d,r,t+d)).convert('L').resize((40,16))
        rows=[ImageStat.Stat(patch.crop((3,i,37,i+1))).stddev[0] for i in range(16)]
        return sum(rows[4:13])/9-.3*sum(rows[:2]+rows[-2:])/4-14*abs(d)/h
    shift=max([0]+[round(h*i/12) for i in (-3,-2,-1,1,2,3)],key=merit)
    return (x,y+shift,r,t+shift)
