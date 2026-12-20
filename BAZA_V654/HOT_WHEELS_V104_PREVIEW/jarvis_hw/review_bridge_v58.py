"""Recompute V46 with verified original evidence, adapt to V36/V40/V41 review."""
import tempfile,shutil,json
from pathlib import Path
from .workflow import read_saved,read_input,digest,review_html
from .replay_v46 import run
from .bridge import prepare
from .transfer import encoded

def build(saved,catalog,out):
    saved,out=Path(saved),Path(out)
    if out.exists() or out.is_symlink():raise FileExistsError(out)
    if out.resolve().is_relative_to(saved.resolve()):raise ValueError('Output inside saved scan')
    scan,blob,source,hashes,original=read_saved(saved)
    cat_hash=digest(read_input(catalog));_,_,_,report=run(scan,catalog)
    if digest(read_input(catalog))!=cat_hash:raise ValueError('Catalog changed during replay')
    report['input_hashes']={'saved_evidence':hashes,'catalog':cat_hash,'regions':None}
    tmp=Path(tempfile.mkdtemp(prefix='.v58-',dir=out.parent))
    try:
        files={'report.json':encoded(report),'scan.json':original['scan.json'],'review.html':review_html(report,blob).encode(),source:blob}
        for n,b in files.items():(tmp/n).write_bytes(b)
        (tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(b)}  {n}\n' for n,b in sorted(files.items())))
        plan=prepare(saved,tmp)
        # A new empty output is reserved; never replace an existing review.
        out.mkdir(mode=0o700)
        try:
            for p in tmp.iterdir():
                with (out/p.name).open('xb') as f:f.write(p.read_bytes())
            if prepare(saved,out)!=plan:raise ValueError('Inputs changed during review preparation')
        except BaseException:
            shutil.rmtree(out);raise
    finally:shutil.rmtree(tmp)
    return plan
