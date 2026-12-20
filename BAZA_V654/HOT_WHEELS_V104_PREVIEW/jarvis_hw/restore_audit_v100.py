"""Audit coverage of all collections after relocation, against one anchored registry."""
import json
from . import lineage_v98 as lineage, portfolio_sources_v87 as src, portfolio_finance_v89 as finance
from .transfer import encoded
from .workflow import digest,read_input

def audit(previous,entries,*,parent_sha256):
    reg=json.loads(read_input(previous))
    if digest(encoded(reg))!=parent_sha256:raise ValueError('Registry anchor mismatch')
    expected={b['id'] for b in reg['state']['bindings']};ids=[x['collection'] for x in entries]
    if len(ids)!=len(set(ids)) or set(ids)!=expected:raise ValueError('Restore coverage incomplete or duplicated')
    proofs=[lineage.audit(previous,e['collection'],e['package'],e['restored'],parent_sha256=parent_sha256,package_sha256=e['package_sha256']) for e in entries]
    specs=[p['spec'] for p in proofs];loaded=src.load(specs)
    if any(x['report']['as_of']!=reg['state']['as_of'] for x in loaded):raise ValueError('Report date mismatch')
    return dict(schema='jarvis-restore-audit-v100',complete=True,proofs=proofs,specs=specs,finance=finance.consolidate(loaded),activated=False,source_authenticated=False)
