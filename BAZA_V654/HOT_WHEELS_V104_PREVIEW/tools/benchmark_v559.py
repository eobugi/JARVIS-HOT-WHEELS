import random,time,statistics
from PIL import Image
from jarvis_hw.align_v535 import scope,shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit

def main():
    rng=random.Random(559)
    pairs=[tuple(Image.frombytes('L',(32,12),rng.randbytes(384)) for _ in range(2)) for i in range(40)]
    for reuse in (1,2,3,5):
        for threshold in (0,2,3,4):
            samples=[]
            for _ in range(5):
                with scope('adaptive',promotion_after=max(2,threshold)):
                    start=time.perf_counter()
                    prepared=[(q,(shifts if threshold else old_shifts)(r)) for q,r in pairs]
                    for i in range(reuse):
                        for q,b in prepared: (fit if threshold else old_fit)(q,b)
                    samples.append(time.perf_counter()-start)
            print(reuse,threshold,round(statistics.median(samples)*1000,3))
if __name__=='__main__':main()
