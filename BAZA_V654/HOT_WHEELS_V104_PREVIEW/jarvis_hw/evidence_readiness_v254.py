"""Offline audit of the two supplied catalogs and the blank sales template."""
import argparse,csv,io,json,zipfile
from pathlib import Path
from .catalog_source_audit_v253 import audit
from .sales_intake_v62 import FIELDS
from .workflow import digest

def inspect(root):
    root=Path(root); catalog=audit(root/'KATALOGI');raw=(root/'SZABLON_SPRZEDAZY_V159.csv').read_bytes()
    if len(raw)>300000:raise ValueError('Template size')
    rows=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),delimiter=';',strict=True)
    if tuple(rows.fieldnames or ())!=FIELDS:raise ValueError('Template schema')
    if list(rows):raise ValueError('Expected blank template, not sale evidence')
    return dict(schema='jarvis-evidence-readiness-v254',catalog=catalog,sales_template_sha256=digest(raw),sales_template_data_rows=0,real_sale_evidence_authenticated=False,prices_available_from_inspected_files=False,price_coverage_established=False,live_actions=False,iphone_alarm_verified=False,ebay_live_verified=False)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default=str(Path(__file__).resolve().parents[2]));a=p.parse_args(argv)
    try:out=inspect(a.root)
    except (ValueError,OSError,KeyError,TypeError,csv.Error,zipfile.BadZipFile):print('{"state":"audit_failed"}');return 1
    print(json.dumps(out,sort_keys=True));return 0
if __name__=='__main__':raise SystemExit(main())
