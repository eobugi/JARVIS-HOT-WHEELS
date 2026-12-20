"""V400-404 offline Apple review desk, evidence ranking and prospective test gate."""
import argparse, html, json, zipfile
from pathlib import Path
from . import apple_review_v399 as apple, review_desk_v379 as manual, recognition_v374 as recog
from . import holdout_protocol_v110 as holdout
from .evidence import FLAGS
from .rank import Catalog
from .workflow import digest, read_input
from .transfer import encoded, write_new
from .monitor_config_v140 import private_dir
from .collection_operator_v169 import write_html

SCHEMA='jarvis-apple-desk-v404'
APP='HOT_WHEELS_V104_PREVIEW'
CAT='KATALOGI/JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip'
REF='JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/examples/real_photos/variant_references.json'
SWIFT='JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/app/vision_text.swift'
PHOTOS='PRZEKAZANIE_HW4_R3/TEST_KOLEKCJI/JARVIS_V304_TEST_KOLEKCJI_51.zip'

# V400: generate predictions directly from bound OCR evidence, never score labels.
def build(raw,frozen,images,catalog,refs,photos,quantity):
    if frozen.get('catalog_sha256')!=digest(read_input(catalog)):raise ValueError('Catalog mismatch')
    groups=apple.import_reads(raw,frozen,images)
    index=apple.Index(Catalog(catalog)); rows=[]; evidence={}
    for i,g in sorted(groups.items()):
        r=apple.review(index,g); anchor=g['gray']
        names=[c['name'] for c in r['candidates']]
        # V401: variant clues use preferred profiles only; OCR is not confirmation.
        lines=[l for p in apple.PREFERRED for l in g[p]['lines']]
        opts=recog.variant_options(dict(candidates=names,lines=lines),refs)
        rows.append(dict(index=i,source_sha256=anchor['source_sha256'],crop_box=anchor['crop_box'],preferred_review_name=r['preferred_review_name'],candidates=names,blocks=r['blocks'],variant_options=opts))
        evidence[anchor['source_sha256'][:16]+'-L%04d'%i]=dict(preferred=r['preferred_review_name'],ranked=r['candidates'],reads=g,blocks=r['blocks'],confirmed=False)
    # V379 provides physical photo/crop binding and normal manual decision schema.
    source=dict(schema='jarvis-recognition-v374',rows=rows,apple_sha256=digest(encoded(raw)),frozen_sha256=digest(encoded(frozen)),refs_sha256=digest(encoded(refs)),**FLAGS)
    d=manual.desk(source,photos,quantity)
    if set(evidence)!={r['id'] for r in d['rows']}:raise ValueError('Region mismatch')
    d['apple_evidence']=evidence
    d['apple_meta']=dict(schema=SCHEMA,apple_report_sha256=digest(encoded(raw)),catalog_sha256=frozen['catalog_sha256'],remote_image_hash_verified=False,independent_reads=False,independent_holdout=False,**FLAGS)
    return d

# V402: ranked evidence and a clear preferred/abstained status, no auto-populated fields.
def render(d):
    if d.get('apple_meta',{}).get('schema')!=SCHEMA:raise ValueError('Not Apple desk')
    result=manual.render(d).replace('JARVIS V379 | Weryfikacja','JARVIS V404 | Weryfikacja')
    e=lambda x:html.escape(str(x),quote=True)
    for r in d['rows']:
        v=d['apple_evidence'][r['id']];tag='<section data-id="'+e(r['id'])+'">'
        if result.count(tag)!=1:raise ValueError('Invalid section binding')
        hints=''.join('<li>'+e(c['name'])+' | dokładne profile: '+e(', '.join(c['exact_profiles']) or 'brak')+' | przybliżone: '+e(', '.join(c['approx_profiles']) or 'brak')+' | '+('zakres niepewny' if c['excluded'] or not c['eligible'] else 'w katalogu')+'</li>' for c in v['ranked'])
        raw=''.join('<li>'+e(p)+': '+e(' / '.join(l['text'] for l in v['reads'][p]['lines']) or 'brak tekstu')+'</li>' for p in apple.PROFILES)
        details='<p><strong>Preferowana sugestia do sprawdzenia: </strong>'+e(v['preferred'] or 'brak, wymagana ręczna decyzja')+'</p><ol>'+hints+'</ol><details><summary>Odczyty Apple Vision (threshold tylko audyt)</summary><ul>'+raw+'</ul><p>Profile tego samego kadru nie są niezależnymi dowodami. Pewność OCR nie jest pewnością modelu. Pochodzenie odczytu M1 nie jest kryptograficznie potwierdzone.</p></details>'
        result=result.replace(tag,tag+details,1)
    return result

# V403: freeze ranking implementation and development image fingerprints before new labels.
def freeze(root):
    root=Path(root).resolve()
    paths=[str(p.relative_to(root)) for p in (root/APP/'jarvis_hw').glob('*.py')]
    paths += [CAT,REF,SWIFT,PHOTOS,APP+'/known_development.json',APP+'/checkpoints/v370_374/prospective_protocol.json']
    known=holdout.known_hashes(json.loads(read_input(root/APP/'checkpoints/v370_374/prospective_protocol.json'))['development_photos'])
    with zipfile.ZipFile(root/PHOTOS) as z:
        photos=[z.read(i) for i in z.infolist() if i.filename.startswith('originals/') and not i.is_dir()]
    known |= {digest(b) for b in photos}
    f=holdout.freeze(root,paths,known,photos)
    return dict(schema='jarvis-apple-holdout-v404',freeze=f,freeze_sha256=digest(encoded(f)),independent_holdout_executed=False,protocol=['New physical collection; not another angle of a development collection.','Freeze separate human label reference before revealing predictions.','Record all readable labels, unknowns, exact and near matches; manual crop metrics are not detection metrics.','Run Apple Vision on M1; retain raw readings and image hashes.','Report preferred correct, preferred wrong, abstained, candidate recall and scope separately.'],**FLAGS)

def intake(root,packet,expected,photo,ref):
    if packet.get('schema')!='jarvis-apple-holdout-v404' or digest(encoded(packet))!=expected:raise ValueError('Protocol hash mismatch')
    r=holdout.gate(root,packet['freeze'],packet['freeze_sha256'],read_input(photo),ref)
    return dict(receipt=r,protocol_sha256=expected,independent_holdout_executed=False,ocr_executed=False,**FLAGS)

# V404: local CLI; output files new and in a private directory; V379 apply unchanged.
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True)
    b=s.add_parser('build')
    for n in ('apple','frozen','images','catalog','refs','photos'):b.add_argument(n)
    b.add_argument('--quantity',type=int,required=True);b.add_argument('--out',required=True);b.add_argument('--html',required=True)
    f=s.add_parser('freeze');f.add_argument('root');f.add_argument('--out',required=True)
    i=s.add_parser('intake');i.add_argument('root');i.add_argument('protocol');i.add_argument('expected');i.add_argument('photo');i.add_argument('reference');i.add_argument('--out',required=True)
    a=p.parse_args(argv);load=lambda x:json.loads(read_input(x))
    private_dir(Path(a.out).parent)
    if a.cmd=='build':
        private_dir(Path(a.html).parent)
        if Path(a.out).exists() or Path(a.html).exists() or Path(a.out).resolve()==Path(a.html).resolve():raise FileExistsError('New outputs required')
        d=build(load(a.apple),load(a.frozen),a.images,a.catalog,load(a.refs),a.photos,a.quantity)
        page=render(d);write_new(a.out,d);write_html(a.html,page)
        print(json.dumps(dict(regions=len(d['rows']),with_candidates=sum(bool(r['candidates']) for r in d['rows']),preferred=sum(bool(r['preferred']) for r in d['rows']),confirmed=0)))
    elif a.cmd=='freeze':
        packet=freeze(a.root);write_new(a.out,packet);print(digest(encoded(packet)))
    else:write_new(a.out,intake(a.root,load(a.protocol),a.expected,a.photo,load(a.reference)))
if __name__=='__main__':main()
