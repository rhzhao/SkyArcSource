"""Read-only cross-check with the current package's own validator under a separate temporary directory."""
from check_pair import data
from collect import *
import tempfile,shutil
def source_for(build):
    path=prov.source(build)/'platform/Apple/duo-nora.py'
    require(sha(path)+'  platform/Apple/duo-nora.py' in (prov.snap(build)/'source.sha256').read_text().splitlines(),'validator altered')
    return path
def extra(label):
    r=P/'runs'/slug(label)
    d=load(r/'spec.json')
    nora=runpy.run_path(str(source_for(d['build'])))
    meta=dict(arm=d['arm'],mode=d['kind'],period=d['period'],build=d['build'],ids=nora['LABELS'],model='Arc07',quality=1,weather=0,run=d['label'])
    with tempfile.TemporaryDirectory(dir=P/'tmp') as tmp:
        dest=Path(tmp)
        put(dest/'run.json',meta)
        shutil.copy2(r/'launch.log',dest/'launch.log')
        shutil.copytree(r/'data',dest/'data')
        result=nora['validate'](dest)
    require(not result.get('exclude',[]) and not result.get('missing_callbacks',0),'excluded run '+str(result.get('exclude')))
    return result
if __name__=='__main__':
    for name in sys.argv[1:]:
        data(name)
        v=extra(name)
        print(name,v.get('exclude',[]),v.get('thermal'),v.get('battery'))
