"""Separate low support proposals; retain all deferred candidates for review."""
from .columns_v465 import support
from .merge_v462 import overlap
def select(rows):
    kept=[]
    deferred=[]
    for row in rows:
        count=support(row['box'],rows)
        strength=row['candidates'][0]['combined'] if row['candidates'] else 0
        row=dict(row,neighbors=count)
        if strength<.5 or (count<2 and len(row['hints'])<2 and strength<.75) or (row['error']>13 and count<2):
            deferred.append(dict(row,filter_reason='low_support'))
        elif any(overlap(row['box'],other['box'])>.38 for other in kept):
            deferred.append(dict(row,filter_reason='overlap'))
        else:kept.append(row)
    return kept,deferred
