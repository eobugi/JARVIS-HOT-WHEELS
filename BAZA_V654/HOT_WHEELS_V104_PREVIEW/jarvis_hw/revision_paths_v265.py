"""Preflight local revision destinations without creating anything."""
from pathlib import Path
from itertools import combinations


def overlap(a,b):
    return a == b or a in b.parents or b in a.parents


def checked_paths(paths, specs, *, writes):
    raw=tuple(Path(p) for p in paths)
    if any(p.is_symlink() for p in raw):
        raise ValueError('Symlink revision path')
    resolved=tuple(p.resolve() for p in raw)
    if any(overlap(a,b) for a,b in combinations(resolved,2)):
        raise ValueError('Overlapping revision paths')
    sources=[Path(s[k]).resolve() for s in specs for k in ('receipt','batch','operations')]
    for index in writes:
        p=resolved[index]
        if not p.parent.is_dir():
            raise ValueError('Destination parent missing or not a directory')
        if any(overlap(p,s) for s in sources):
            raise ValueError('Destination overlaps source')
    return resolved
