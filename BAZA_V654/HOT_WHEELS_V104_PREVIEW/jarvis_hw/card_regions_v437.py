from PIL import ImageOps

def overlap(a,b):
    x,y,r,t=a
    u,v,s,w=b
    return max(0,min(r,s)-max(x,u))*max(0,min(t,w)-max(y,v))/min((r-x)*(t-y),(s-u)*(w-v))

def candidates(image,columns):
    if type(columns)!=int or not 1<=columns<=12:raise ValueError('columns')
    W,H=image.size
    if W*H>24000000 or H>4*W or W<columns*32:raise ValueError('dimensions')
    w=columns*40
    h=round(H*w/W)
    small=image.convert('RGB').resize((w,h))
    maps=[]
    for predicate in (lambda r,g,b:b>r+45 and b>g+18 and g>r+12,
                      lambda r,g,b:min(r,g,b)>154 and max(r,g,b)-min(r,g,b)<48):
        table=[[0]*(w+1)]
        for y in range(h):
            row=[0]
            count=0
            for x in range(w):
                count+=predicate(*small.getpixel((x,y)))
                row.append(table[-1][x+1]+count)
            table.append(row)
        maps.append(table)
    def mean(k,x,y,a,b):
        m=maps[k]
        return (m[y+b][x+a]-m[y][x+a]-m[y+b][x]+m[y][x])/(a*b)
    options=[]
    for a in (30,34,38,42):
        for y in range(h-a+1):
            for x in range(w-a+1):
                blue=mean(0,x,y,a,9)
                white=mean(1,x,y+a-6,a,6)
                score=blue+white*.68-.35*mean(0,x,y+a-10,a,10)
                if blue>.28 and white>.11 and score>.60:
                    options.append((score,(x,y,x+a,y+a)))
    boxes=[]
    for score,b in sorted(options,reverse=True):
        if all(overlap(b,c)<.13 for _,c in boxes):boxes.append((score,b))
        if len(boxes)>=100:break
    return [(s,tuple(round(p*(W/w if i%2==0 else H/h)) for i,p in enumerate(b))) for s,b in boxes]

def regions(image,columns=5):
    return sorted([b for _,b in candidates(image,columns)],key=lambda b:(b[1],b[0]))

def lower_card(im,b):
    x,y,r,t=b
    return im.crop((x,round(y+.51*(t-y)),r,round(t-.09*(t-y))))
