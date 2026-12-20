"""One read-only command for the separate M1 acceptance, no business database."""
import json
from . import device_check,photo_acceptance

def run():
    device=device_check.report()
    if not device['release']['ok']:return {'device':device,'photo_test':'blocked_by_integrity'}
    photo=photo_acceptance.run()
    device['vision_executed']=photo['native_ocr']=='executed'
    return {'device':device,'photo_test':photo}
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
