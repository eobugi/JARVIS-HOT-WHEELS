"""Visible segment evaluation; separate from physical package counts and name accuracy."""
from .geometry import evaluate_regions,checked,iou
from .evidence import FLAGS
from .workflow import digest
from .transfer import encoded
from .annotation import validate_reference,SCHEMA,make_page

SCHEMA_VISIBLE='jarvis-visible-segment-reference-v114'

def annotation_page(blob):
    return make_page(blob).replace(SCHEMA,SCHEMA_VISIBLE).replace('package_reference','visible_segment_reference').replace('obrysować każde opakowanie','obrysować widoczny prostokątny fragment każdego opakowania, bez zgadywania zasłoniętych części').replace('także gdy nie ma opakowań','także gdy nie ma widocznych fragmentów').replace('JARVIS V37','JARVIS V114')


def evaluate(proposals,reference,blob):
    if proposals.get('schema')!='jarvis-visible-segments-v107' or proposals.get('region_kind')!='visible_segment_proposal' or proposals.get('source_sha256')!=digest(blob) or any(proposals.get(k) is not False for k in FLAGS) or proposals.get('physical_count') is not None:raise ValueError('Wrong segment evidence')
    if reference.get('schema')!=SCHEMA_VISIBLE or reference.get('region_kind')!='visible_segment_reference':raise ValueError('Wrong reference kind')
    validate_reference(dict(reference,schema=SCHEMA,region_kind='package_reference'),blob)
    for r in checked(proposals['regions']):
        if r.get('confirmed') is not False:raise ValueError('Confirmed segment not permitted')
    p=dict(proposals,region_kind='package_proposal');ref=dict(reference,region_kind='package_reference')
    metrics={str(t):evaluate_regions(p,ref,t) for t in (.3,.5,.75)}
    return dict(schema='jarvis-segment-evaluation-v114',source_sha256=digest(blob),reference_sha256=digest(encoded(reference)),proposal_sha256=digest(encoded(proposals)),metrics=metrics,physical_count=None,independence_verified=False,**FLAGS)
