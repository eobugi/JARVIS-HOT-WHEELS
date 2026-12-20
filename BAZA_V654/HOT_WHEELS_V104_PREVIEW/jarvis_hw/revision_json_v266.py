"""Unambiguous local revision JSON; existing canonical hash format is unchanged."""
import json
from .workflow import read_input
from .transfer import encoded


def _pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError('Duplicate revision JSON field')
        result[k]=v
    return result


def _constant(value):
    raise ValueError('Nonfinite revision JSON value')


def read_revision(path):
    data=json.loads(read_input(path),object_pairs_hook=_pairs,parse_constant=_constant)
    if not isinstance(data,dict):
        raise ValueError('Invalid revision JSON object')
    encoded(data) # also rejects overflowing float exponents
    return data
