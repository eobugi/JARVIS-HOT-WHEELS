from .card_regions_v437 import candidates

def detect(image):
    choices=[]
    for cols in range(1,min(9,image.width//32)+1):
        rows=candidates(image,cols)
        # Reward well supported coverage, penalize small fragments.
        quality=sum((s-.55)**.5*(b[2]-b[0])**2 for s,b in rows)
        choices.append((quality,cols,rows))
    peak=max((q for q,_,_ in choices),default=0)
    quality,cols,rows=next((x for x in choices if x[0]>=.97*peak),(0,None,[]))
    return dict(columns=cols if rows else None,boxes=sorted([b for _,b in rows],key=lambda b:(b[1],b[0])),
                scores={str(c):round(q,3) for q,c,_ in choices})
