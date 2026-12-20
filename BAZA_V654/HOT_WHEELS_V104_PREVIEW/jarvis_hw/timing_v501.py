"""Measure local work without claiming a speedup."""
from time import perf_counter

def measured(fn,*args):
    start=perf_counter()
    result=fn(*args)
    return result,max(0,perf_counter()-start)
