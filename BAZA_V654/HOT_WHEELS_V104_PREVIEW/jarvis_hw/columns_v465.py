"""Estimate local row support without fixed column count."""
def support(box,rows):
    x,y,r,t=box
    w,h=r-x,t-y
    slots=set()
    for row in rows:
        a,b,c,d=row['box']
        dy=(b+d-y-t)/(2*h)
        if .72<=abs(dy)<=3.4 and abs(a+c-x-r)<.42*w:
            slots.add(round(dy))
    return len(slots)
