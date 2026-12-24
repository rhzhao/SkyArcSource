"""Only prebuilt host dependencies, no build-system invocation."""
from pathlib import Path
import patch

def deps():
    build=sorted((patch.D/'target').glob('native-*/release/build'))[0]
    flags=[]
    for name in ('serde_json','flate2'):
        lib=sorted((build/name).glob('*/out/lib'+name+'-*.rlib'))[-1 if name=='serde_json' else 0]
        flags+=['--extern',name+'='+str(lib)]
    for directory in build.glob('*/*/out'):
        flags+=['-L','dependency='+str(directory)]
    return flags
