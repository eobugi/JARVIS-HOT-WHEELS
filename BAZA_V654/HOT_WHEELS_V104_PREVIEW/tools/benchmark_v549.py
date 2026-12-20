import random,time,statistics
from PIL import Image
from jarvis_hw.align_v535 import scope,shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit

def main():
    rng=random.Random(549)
    pairs=[tuple(Image.frombytes('L',(32,12),rng.randbytes(384)) for _ in range(2)) for i in range(80)]
    for name in ('original','auto'):
        with scope('auto') as state:
            fn,prep=(old_fit,old_shifts) if name=='original' else (fit,shifts)
            for reuse in (1,5):
                samples=[]
                for _ in range(7):
                    start=time.perf_counter()
                    prepared=[(q,prep(ref)) for q,ref in pairs]
                    for i in range(reuse):
                        for q,v in prepared: fn(q,v)
                    samples.append(time.perf_counter()-start)
                print(name,reuse,f'{statistics.median(samples)*1000:.3f} ms')
if __name__=='__main__':main()
