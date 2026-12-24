"""Read-only cross-check with Build 225's own validator under a separate temporary directory."""
from check_pair import data
from collect import *
import tempfile,shutil
source=Path(os.environ['W'])/'platform/Apple/duo-nora.py'
nora=runpy.run_path(str(source))
def extra(label):
    r=P/'runs'/label
    d=load(r/'spec.json')
    meta=dict(arm=d['arm'],mode=d['kind'],period=d['period'],build=225,ids=nora['LABELS'],model='Arc07',quality=1,weather=0,run=d['label'])
    with tempfile.TemporaryDirectory(dir=P/'tmp') as tmp:
        dest=Path(tmp)
        put(dest/'run.json',meta)
        shutil.copy2(r/'launch.log',dest/'launch.log')
        shutil.copytree(r/'data',dest/'data')
        result=nora['validate'](dest)
    return result
if __name__=='__main__':
    for name in sys.argv[1:]:
        data(name)
        v=extra(name)
        print(name,v.get('exclude',[]),v.get('thermal'),v.get('battery'))
