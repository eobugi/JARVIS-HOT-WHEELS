"""EBAY71: read-only local capability diagnostic, never install software."""
import os,platform,sys,subprocess,importlib.util
from pathlib import Path

def swift_path():
    if sys.platform!='darwin':return None
    try:
        result=subprocess.run(['/usr/bin/xcode-select','-p'],capture_output=True,text=True,timeout=5,check=True)
        dev=Path(result.stdout.strip())
        if not result.stdout.strip() or not dev.is_absolute() or not dev.is_dir():return None
        for p in (dev/'usr/bin/swift',dev/'Toolchains/XcodeDefault.xctoolchain/usr/bin/swift'):
            if p.is_file() and os.access(p,os.X_OK):return p
    except (OSError,subprocess.SubprocessError):pass
    return None

def report():
    from verify_release import verify
    root=Path(__file__).resolve().parents[1]
    try: count=verify(root); integrity={'ok':True,'files':count}
    except (ValueError,OSError) as exc:integrity={'ok':False,'error':str(exc)}
    pillow=False
    try:
        from PIL import Image
        pillow=Image.new('RGB',(32,32)).size==(32,32)
    except (ImportError,OSError,AttributeError):pass
    return {'system':platform.system(),'architecture':platform.machine(),'python':platform.python_version(),'python_supported':sys.version_info>=(3,9),'release':integrity,'pillow_smoke':pillow,'swift_present':swift_path() is not None,'vision_executed':False,'installed_anything':False,'network_used':False}
