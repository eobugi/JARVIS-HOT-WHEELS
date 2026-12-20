"""EBAY25: isolated offline readiness smoke test; never opens real data or eBay."""
import tempfile,platform,sys,json,threading,urllib.request
from pathlib import Path
from .ui import LocalServer,NAV

def probe():
    report={'python':platform.python_version(),'system':platform.system(),'machine':platform.machine(),'supported_python':sys.version_info>=(3,9),'isolated':True,'visual_acceptance':False,'ebay_access':False,'physical_m1_acceptance':False,'routes':{}}
    if not report['supported_python']:return report
    with tempfile.TemporaryDirectory(prefix='jarvis-ebay-smoke-') as tmp:
        root=Path(tmp)
        with LocalServer(root/'catalog.sqlite3',root/'photos') as server:
            t=threading.Thread(target=server.serve_forever);t.start()
            try:
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                for path in NAV:
                    with opener.open(server.url+path,timeout=5) as r:
                        report['routes'][path]=r.status==200 and b'JARVIS' in r.read()
            finally:server.shutdown();t.join()
    report['http_smoke_pass']=all(report['routes'].values()) and len(report['routes'])==len(NAV)
    return report
if __name__=='__main__':
    result=probe();print(json.dumps(result,ensure_ascii=False,indent=2));sys.exit(0 if result.get('http_smoke_pass') else 1)
