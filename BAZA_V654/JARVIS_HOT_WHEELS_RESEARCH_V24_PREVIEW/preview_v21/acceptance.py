"""Read-only release acceptance in an isolated test environment; no install or live eBay."""
import argparse,json,os,platform,subprocess,sys
from pathlib import Path
from verify_release import verify
ROOT=Path(__file__).resolve().parents[1]
SUITES=['preview_v21.test_ocr_edges','preview_v21.test_portfolio','preview_v20.test_workbench','preview_v19.test_panel','preview_v18.test_workflow','preview_v17.test_workflow','preview_v16.test_layout_labels','preview_v15.test_name_match','test_research_portfolio','test_unowned_lot_v6']
def main():
    p=argparse.ArgumentParser();p.add_argument('--native',action='store_true');args=p.parse_args()
    count=verify(ROOT);print('SHA256 OK:',count,flush=True)
    env=os.environ.copy();env['PYTHONPATH']=os.pathsep.join(str(ROOT/x) for x in ('','tests','preview_v15','preview_v16'));env['PYTHONDONTWRITEBYTECODE']='1'
    result=subprocess.run([sys.executable,'-B','-m','unittest','-v',*SUITES],cwd=ROOT,env=env)
    if result.returncode:raise SystemExit(result.returncode)
    native='NOT_REQUESTED'
    if args.native:
        if platform.system()!='Darwin' or platform.machine()!='arm64':raise SystemExit('Test natywny wymaga macOS arm64')
        result=subprocess.run([sys.executable,'-B',str(ROOT/'preview_v16/native_check.py')],cwd=ROOT,env=env)
        native='EXECUTED' if result.returncode==0 else 'FAILED'
    print(json.dumps(dict(system=platform.system(),machine=platform.machine(),release_files=count,selected_regressions='PASS',native_ocr=native,native_accuracy_verified=False,independent_images_tested=False,chrome_visual_tested=False,live_ebay_tested=False,business_database_used=False,production_approved=False)),flush=True)
    if native=='FAILED':raise SystemExit(1)
if __name__=='__main__':main()
