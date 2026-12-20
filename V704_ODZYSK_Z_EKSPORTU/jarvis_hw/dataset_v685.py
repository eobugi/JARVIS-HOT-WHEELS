"""Recompute a comparison from its original inputs, not merely its checksum."""
from .dataset_v684 import compare
from .evaluation_v668 import verify


def replay(before, after, comparison):
    if not verify(comparison):
        raise ValueError('comparison checksum mismatch')
    expected = compare(before, after)
    if comparison != expected:
        raise ValueError('comparison replay mismatch')
    return expected
