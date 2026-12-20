"""Scan-local lazy vector promotion with a conservative memory reservation."""
from dataclasses import dataclass
from . import vector_v545 as vector
from .fast_v471 import fit as old_fit

@dataclass
class LazyBank:
    original: tuple
    owner: object
    uses: int = 0
    prepared: object = None
    denied: bool = False

def fit(q, bank, state):
    if state is not bank.owner or q.mode != 'L' or q.size != (32,12):
        return old_fit(q, bank.original)
    bank.uses += 1
    if state.get('expected_reuse') is not None and state['expected_reuse'] < state.get('minimum_reuse',3) and not bank.denied and bank.prepared is None:
        bank.denied = True
        state['planned_skips'] = state.get('planned_skips',0)+1
    if bank.uses >= state.get('promotion_after',2) and bank.prepared is None and not bank.denied:
        # Reserve persistent array plus conservative temporary workspace.
        needed = len(bank.original)*208*8
        if vector.np is None or state['reserved_bytes']+needed > state['budget_bytes']:
            bank.denied = True
            state['promotion_denied'] += 1
        else:
            try:
                candidate = vector.prepare(bank.original)
                if isinstance(candidate, vector.Bank):
                    bank.prepared = candidate
                    state['reserved_bytes'] += needed
                    state['promotions'] += 1
                else:
                    bank.denied = True
                    state['promotion_denied'] += 1
            except MemoryError:
                bank.denied = True
                state['promotion_denied'] += 1
    state['comparisons'] += len(bank.original)
    if bank.prepared is not None and vector.np is not None:
        try:
            result = vector.fit(q, bank.prepared)
        except MemoryError:
            bank.prepared = None
            bank.denied = True
            state['reserved_bytes'] -= len(bank.original)*208*8
            state['runtime_fallbacks'] = state.get('runtime_fallbacks',0)+1
        else:
            state['vector_fits'] += 1
            return result
    state['pillow_fits'] += 1
    return old_fit(q, bank.original)
