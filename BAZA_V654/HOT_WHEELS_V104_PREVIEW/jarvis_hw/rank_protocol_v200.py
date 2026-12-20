"""Freeze catalogue and ranking policy before evaluating a new cohort."""
from copy import deepcopy
from .study_freeze_v195 import freeze as ocr_freeze, verify as ocr_verify
from .workflow import digest, read_input
from .transfer import encoded
from .rank import Catalog

POLICY = {'pipeline':['baseline','rescue'], 'assignment':'unique_center_single_region',
          'identity':'catalogue_key_not_variant','minimum_score':0.90,
          'minimum_margin':0.08,'minimum_ocr':0.80,
          'scope':'eligible_only','decision':'exact_full_line_manual_review_only'}

def freeze(catalog):
    blob=read_input(catalog); cat=Catalog(catalog)
    if not cat.eligible_count:raise ValueError('Empty eligible catalogue')
    plan=ocr_freeze()
    return dict(schema='jarvis-rank-protocol-v200',ocr_plan=plan,
                ocr_anchor=digest(encoded(plan)),catalog_sha256=digest(blob),
                eligible_keys=cat.eligible_count,policy=deepcopy(POLICY),
                independence_verified=False,automatic_promotion=False)

def verify(protocol,anchor,catalog):
    if digest(encoded(protocol))!=anchor:raise ValueError('Ranking anchor mismatch')
    if protocol!=freeze(catalog):raise ValueError('Ranking policy, catalogue or code changed')
    ocr_verify(protocol['ocr_plan'],protocol['ocr_anchor'])
    return protocol
