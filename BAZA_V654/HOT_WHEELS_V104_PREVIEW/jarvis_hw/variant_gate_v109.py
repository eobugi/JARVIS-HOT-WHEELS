"""Variant evidence triage: exact code scope, conflict detection, no variant approval."""
from collections import defaultdict
from .variants import inspect
from .evidence import FLAGS
from .rank import identity_tokens


def triage(report,refs,refs_hash):
    audit=inspect(report,refs,refs_hash);by_code=defaultdict(set)
    for r in refs:
        by_code[r['code']].add((tuple(identity_tokens(r['casting'])),r['year'],r['series'],r['series_no'],r['color'],r.get('markings',''),r.get('collector_no','')))
    raw={r['id']:r for r in report['rows']}
    for row in audit['rows']:
        original=raw[row['id']];names={tuple(identity_tokens(c['name'])) for c in original['candidates']}
        for opt in row['options']:
            ref=opt['reference'];code=ref['code'];agreements=opt['ocr_agreements'];conflicts=list(opt['conflicts'])
            if len(by_code[code])!=1:conflicts.append('catalog_code_multiple_variant_signatures')
            if tuple(identity_tokens(opt['candidate_name']))!=tuple(identity_tokens(ref['casting'])):conflicts.append('normalized_casting_collision')
            if original['status']=='scope_review' or original['excluded_scope']:conflicts.append('scope_unresolved')
            high_code=[e for e in agreements.get('code',[]) if e['confidence']>=.85]
            # Code agreement only within this OCR line. Do not assign other nearby text or geometry.
            if conflicts:level='conflicting_evidence'
            elif high_code and len(names)==1:level='exact_code_clue_review_required'
            elif high_code:level='casting_ambiguous'
            elif agreements:level='partial_text_clue_only'
            else:level='catalog_option_only'
            opt.update(evidence_level=level,conflicts=conflicts,exact_code_observation_ids=sorted({e['observation_id'] for e in high_code}),confirmed=False,variant_confirmed=False)
        priority={'exact_code_clue_review_required':0,'casting_ambiguous':1,'partial_text_clue_only':2,'catalog_option_only':3,'conflicting_evidence':4}
        row['options'].sort(key=lambda o:(priority[o['evidence_level']],o['reference']['code']))
        row['exact_code_clues']=sum(o['evidence_level']=='exact_code_clue_review_required' for o in row['options']);row['automatic_selection']=False
    audit.update(schema='jarvis-variant-gate-v109',automatic_selection=False,visual_identity_verified=False,**FLAGS)
    return audit
