"""V705-V708: offline Apple-first review, conservative physical-region adapter.
Development replay is separate from native V424 verification. No approval or DB writes.
"""
import argparse, io, json, zipfile
from pathlib import Path
from PIL import Image, ImageOps
from . import apple_photo_flow_v424 as flow, apple_review_session_v429 as text_panel
from . import apple_auto_review_v419 as text_review, apple_auto_v414 as auto
from . import apple_holdout_v409 as geometry, scale_v441 as detector
from . import recognition_v374 as recognition, review_desk_v379 as variant_panel
from . import apple_review_v399 as apple, retry_session_v56 as retry
from .evidence import FLAGS, box_valid
from .rank import Catalog
from .workflow import digest, read_input, read_saved
from .transfer import write_new
from .collection_operator_v169 import write_html


def load(p): return flow.external_json(p)


def image_info(blob):
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height > 24_000_000 or getattr(src,'n_frames',1)!=1: raise ValueError('Image limit')
        orientation=src.getexif().get(274,1)
        if orientation not in range(1,9): raise ValueError('Invalid EXIF orientation')
        return ImageOps.exif_transpose(src).convert('RGB'), orientation


def replay_desk(evidence, photo, expected_result_hash):
    """Partial historical artifacts, hash-linked only, not a V424 full verification."""
    e=Path(evidence); p=load(e/'prepared/prepared.json'); protocol=load(e/'prepared/protocol.json')
    m=load(e/'prepared/input/input.json'); r=load(e/'result/result.json'); raw=load(e/'result/raw.json')
    pred=load(e/'result/prediction.json'); d=load(e/'result/review/desk.json'); complete=load(e/'result/review/complete.json')
    if flow.sha(r)!=expected_result_hash or any(r.get(k) is not False for k in FLAGS): raise ValueError('Result anchor mismatch')
    if (r['prepared_sha256'],r['raw_sha256'],r['prediction_sha256'],r['desk_sha256']) != tuple(flow.sha(x) for x in (p,raw,pred,d)): raise ValueError('Historical hash mismatch')
    if p['protocol_sha256']!=flow.sha(protocol) or p['input_sha256']!=flow.sha(m) or m['protocol_sha256']!=p['protocol_sha256']: raise ValueError('Historical preparation mismatch')
    if not (p['photo_sha256']==m['source_sha256']==d['photo_sha256']==digest(read_input(photo))) or d['size']!=m['size']: raise ValueError('Historical photo mismatch')
    if (d['protocol_sha256'],d['input_sha256'],d['raw_sha256'],d['prediction_sha256'])!=(p['protocol_sha256'],p['input_sha256'],r['raw_sha256'],r['prediction_sha256']): raise ValueError('Desk binding mismatch')
    if complete['desk_sha256']!=r['desk_sha256'] or complete['files']['desk.json']!=digest(read_input(e/'result/review/desk.json')): raise ValueError('Historical review receipt mismatch')
    text_review.check(d,r['desk_sha256'])
    return d,r['desk_sha256']


def fraction(a,b):
    return auto.intersection(a,b)/auto.area(a)


def locate(box,cards):
    if not box_valid(box): raise ValueError('Invalid evidence geometry')
    hits=[(i,fraction(box,c['box'])) for i,c in enumerate(cards)]
    strong=[i for i,f in hits if f>=.8]
    if len(strong)==1 and all(f<=.2 for i,f in hits if i!=strong[0]): return strong[0], 'unique_overlap'
    return None, 'ambiguous' if any(f>0 for _,f in hits) else 'outside'


def assign(d,h,blob):
    text_review.check(d,h); im,orientation=image_info(blob)
    if digest(blob)!=d['photo_sha256'] or list(im.size)!=d['size']: raise ValueError('Photo mismatch')
    w,hh=im.size; detected=detector.detect(im); cards=[]; seen=set()
    for i,b in enumerate(detected['boxes'],1):
        b=list(b); norm=[b[0]/w,b[1]/hh,b[2]/w,b[3]/hh]
        if not box_valid(norm) or tuple(b) in seen: raise ValueError('Invalid detector box')
        seen.add(tuple(b)); cards.append(dict(index=i,box=norm,pixel_box=geometry.pixel_box(norm,w,hh),observations=[],apple_regions=[],supplemental=[]))
        # Avoid float-rounding expansion when the detector already gave exact pixels.
        cards[-1]['pixel_box']=b
    unassigned=[]; ids=set()
    for row in d['rows']:
        for obs in row['observations']:
            if obs['id'] in ids: raise ValueError('Duplicate observation ID')
            ids.add(obs['id']); i,reason=locate(obs['box'],cards)
            item=dict(obs,region_id=row['id'])
            if i is None: unassigned.append(dict(item,reason=reason)); continue
            cards[i]['observations'].append(item)
            if row['id'] not in cards[i]['apple_regions']: cards[i]['apple_regions'].append(row['id'])
    return dict(schema='jarvis-card-assignment-v706',source_sha256=d['photo_sha256'],desk_sha256=h,size=list(im.size),exif_orientation=orientation,coordinate_space='exif_transposed_top_left',detector='V441',detector_details=detected,cards=cards,unassigned=unassigned,excluded_geometry=d['excluded_geometry'],physical_geometry_verified=False,**FLAGS)


def apple_names(card,index):
    # Reuse V399 matcher and V414 clustering. Repeated reads do not count as independent.
    regions=auto.proposals(index,card['observations']); all_names={}; exact=set()
    for row in regions:
        for c in row['candidates']:
            all_names.setdefault(c['name'],[]).append(c)
            if c['exact_tiles'] and c['eligible'] and not c['excluded']: exact.add(c['name'])
    candidates=sorted(all_names)
    # Any competing name stays visible; never silently resolve ambiguity.
    preferred=next(iter(exact)) if len(exact)==1 and len(candidates)==1 else None
    return dict(preferred_review_name=preferred,candidates=candidates,apple_evidence=regions,blocks=[] if preferred else ['apple_name_unresolved'])


def supplement(assignment, photo, v25, v26, *, scanner=None):
    """Recovered V701/V702; never overwrite any Apple candidate or invent confidence."""
    from . import card_ocr_v701 as tess, card_catalog_v698 as names, card_catalog_v702 as ranker
    blob=read_input(photo)
    if digest(blob)!=assignment['source_sha256']: raise ValueError('Supplement photo mismatch')
    im,_=image_info(blob); w,h=im.size
    if not any(not c['name_review']['candidates'] for c in assignment['cards']): return dict(status='not_needed',unassigned=[])
    # V701 must receive the EXIF-normalized pixels, but the original hash remains the anchor.
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'oriented.png'; im.save(p)
        regions=(scanner or tess.scan)(p)
    idx=names.load_catalog(v25,v26); unknown=[]
    for j,reg in enumerate(regions):
        for read in reg['reads']:
            l,t,r,b=read['box']; box=[l/w,t/h,r/w,b/h]; i,reason=locate(box,assignment['cards'])
            item=dict(read,source='tesseract_v701',normalized_box=box,source_region=j,original_band=read['band'],band=f'{j}:{read["band"]}')
            if i is None: unknown.append(dict(item,reason=reason)); continue
            assignment['cards'][i]['supplemental'].append(item)
    for c in assignment['cards']:
        if not c['name_review']['candidates'] and c['supplemental']:
            # Band IDs are local to a V701 region; rank by existing text evidence, not votes.
            q=ranker.decide({},c['supplemental'],idx); c['tesseract_review']=q
            if q['suggested_name']:
                sources=idx[q['suggested_name']]; display=sorted({x['name'] for x in sources})
                c['name_review']['candidates']=display
                if len(display)==1: c['name_review']['preferred_review_name']=display[0]
                c['name_review']['blocks']=['supplemental_text_only']
    return dict(status='fixture' if scanner else 'executed',unassigned=unknown,oriented_pixel_sha256=digest(im.tobytes()),catalog_sha256=[digest(read_input(v25)),digest(read_input(v26))])


def retry_existing(assignment,saved,catalog,swift,session):
    """V56 requires its actual V17 bundle. No synthetic conversion of V424 evidence."""
    scan,blob,*_=read_saved(saved)
    if scan['source_sha256']!=assignment['source_sha256'] or [scan['width'],scan['height']]!=assignment['size']: raise ValueError('Retry source mismatch')
    if not any(not c['name_review']['preferred_review_name'] for c in assignment['cards']): return {'status':'not_needed'}
    result=retry.run(saved,catalog,swift,session)
    return dict(status='separate_v56_review',report=result,automatic_merge=False)


def build(d,h,photo,catalog,refs,*,v25=None,do_tesseract=False,scanner=None):
    blob=read_input(photo); a=assign(d,h,blob); index=apple.Index(Catalog(catalog))
    references=load(refs); recognition.variant_options({'candidates':[],'lines':[]},references)
    for c in a['cards']: c['name_review']=apple_names(c,index)
    a['supplement_status']=supplement(a,photo,v25,catalog,scanner=scanner) if do_tesseract else {'status':'not_requested'}
    for c in a['cards']:
        q=c['name_review']; lines=[]; grouped={}
        for o in c['observations']:
            # Deduplicate exact text only for the catalogue clues; retain all raw observations.
            k=' '.join(o['text'].casefold().split())
            if k and (k not in grouped or o['confidence']>grouped[k]['confidence']): grouped[k]=o
        lines=list(grouped.values())
        opts=recognition.variant_options(dict(candidates=q['candidates'],lines=lines),references)
        c['variant_options']=opts; c['unique_text_count']=len(lines)
    a['catalog_sha256']=digest(read_input(catalog)); a['refs_sha256']=digest(read_input(refs))
    return a,report_from_assignment(a)


def report_from_assignment(a):
    rows=[dict(index=c['index'],source_sha256=a['source_sha256'],crop_box=c['pixel_box'],preferred_review_name=c['name_review']['preferred_review_name'],candidates=c['name_review']['candidates'],blocks=c['name_review']['blocks'],variant_options=c['variant_options']) for c in a['cards']]
    return dict(schema='jarvis-recognition-v374',rows=rows,assignment_sha256=flow.sha(a),**FLAGS)


def export_review(root,out,photo,d,h,a,report,quantity,*,provenance):
    """V429 text panel and V379 physical review via its original contract."""
    if report!=report_from_assignment(a) or a['desk_sha256']!=h or digest(read_input(photo))!=a['source_sha256']:
        raise ValueError('Review binding mismatch')
    out=flow.new_dir(root,out); write_html(out/'text_review.html',text_panel.render(d,h))
    write_new(out/'assignment.json',a); write_new(out/'recognition.json',report)
    variant_status='no_detected_cards'
    if report['rows'] and a['exif_orientation']==1:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'photo.zip'
            with zipfile.ZipFile(p,'w') as z: z.writestr('originals/photo.image',read_input(photo))
            vd=variant_panel.desk(report,p,quantity)
        write_new(out/'variant_desk.json',vd); write_html(out/'variant_review.html',variant_panel.render(vd)); variant_status='review_only'
    elif report['rows']: variant_status='blocked_v379_exif_contract'
    receipt=dict(schema='jarvis-recognition-session-v705',provenance=provenance,desk_sha256=h,assignment_sha256=flow.sha(a),recognition_sha256=flow.sha(report),variant_panel=variant_status,**FLAGS)
    write_new(out/'complete.json',receipt); return receipt


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('root');p.add_argument('photo');p.add_argument('out');p.add_argument('--quantity',type=int,required=True);p.add_argument('--tesseract',action='store_true');p.add_argument('--retry-saved');p.add_argument('--historical-evidence');p.add_argument('--historical-result-hash');a=p.parse_args(argv)
    root=Path(a.root).resolve(); photo=Path(a.photo).resolve(); out=Path(a.out).absolute()
    if not 1<=a.quantity<=1000: p.error('quantity must be 1..1000')
    if bool(a.historical_evidence)!=bool(a.historical_result_hash): p.error('historical evidence requires external result anchor')
    if a.historical_evidence:
        d,h=replay_desk(a.historical_evidence,photo,a.historical_result_hash); provenance='historical_partial_replay'
    else:
        native=out.with_name(out.name+'_v424'); r=flow.run(root,photo,native)
        _,d=flow.verify(root,native/'prepared',r['prepared_sha256'],native/'result',r['result_sha256']); h=r['desk_sha256']; provenance='v424_verified_native_runner_claim'
    cat=root/'KATALOGI/JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip'; v25=root/'KATALOGI/JARVIS_HOT_WHEELS_WIKI_KATALOG_V25.zip'; refs=root/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/examples/real_photos/variant_references.json'
    assignment,report=build(d,h,photo,cat,refs,v25=v25,do_tesseract=a.tesseract)
    if a.retry_saved:
        retry_dir=flow.external(root,out.with_name(out.name+'_v56'))
        if retry_dir.exists(): raise FileExistsError(retry_dir)
        assignment['retry_status']=retry_existing(assignment,a.retry_saved,cat,root/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/app/vision_text.swift',retry_dir)
        report=report_from_assignment(assignment)
    print(json.dumps(export_review(root,out,photo,d,h,assignment,report,a.quantity,provenance=provenance),ensure_ascii=False))

if __name__=='__main__': main()
