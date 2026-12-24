"""Static assembly of I1 interfaces. All source changes are in memory."""
from pathlib import Path
import runpy
import subprocess
import patch
from selfcheck import check, BIN

JOBS=patch.D/'jobs'
def peer(name):
    return runpy.run_path(str(JOBS/name))


def verify():
    i2=peer('01/R3/I2/patch.py')
    mapping=peer('01/R3/I2/map_patch.py')
    motion=peer('01/R3/I2/motion_patch.py')
    c03=peer('01/R3/C03/patch.py')
    v1=peer('05/R3/V1/patch.py')
    v3=peer('05/R3/V3/patch.py')
    gp=peer('02/R3/G1/patch.py')
    files={p.name:p.read_text() for p in (patch.D/'baseline/src218'/patch.APPLE).glob('*.rs')}
    files['trial.rs']=i2['trial'](files['trial.rs'])
    files['ui.rs']=patch.transform('ui.rs',files['ui.rs'])
    files['geometry.rs'],files['scene.rs']=v1['transform'](files['geometry.rs'],files['scene.rs'])
    files['render.rs']=v1['render_hook'](files['render.rs'])
    files['v219.rs']=(JOBS/'05/R3/V1/v219.rs').read_text()
    files['render.rs']=i2['render'](files['render.rs'])
    keys=('mod.rs','host.rs','render.rs')
    for name in keys:
        files[name]=patch.hooks_source(name,files[name],False)
    for rel,old,new in c03['_edits']():
        if rel.startswith(i2['APPLE']):
            name=Path(rel).name
            files[name]=i2['sub'](files[name],old,new)
    for rel,suffix in c03['_appends']():
        files[Path(rel).name]+=suffix
    for g1 in (False,True):
        base=gp['host_sources'](files,g3=True,gc3=True) if g1 else files
        for observer in (False,True):
            mix=base.copy()
            if observer:
                extras,changes=v3['prepare'](mix.__getitem__)
                mix.update(extras)
                mix.update(changes)
            moving=motion['transform'](mix['trial.rs'])
            check('"--motion"' in moving and '"--motion219"' in moving,'motion alias')
            check(motion['transform'](moving,True)==mix['trial.rs'],'motion reverse')
            for name in keys:
                source=mix[name]
                rel=str(patch.APPLE/name)
                if rel in mapping['EDITS']:
                    mapped=mapping['transform'](rel,source)
                    check(mapping['transform'](rel,mapped,True)==source,'map reverse '+name)
                    for marker in patch.HOOK_MARKERS[rel]:
                        check(mapped.count(marker)==1,marker)
                    if name=='render.rs':
                        for marker in i2['HOOK_MARKERS'][rel]:
                            check(mapped.count(marker)==1,marker)
                        check(mapped.index('notice.attach(drawable, out);')<mapped.index('cmd.present_drawable(drawable);')
                              <mapped.index('cmd.commit();',mapped.index('cmd.present_drawable(drawable);')),
                              'lost presentation order')
                else:
                    mapped=source
                stripped=patch.hooks_source(name,source,True)
                check(patch.hooks_source(name,stripped,False)==source,'I1 reverse '+name)
                subprocess.run([BIN/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout'],
                               input=mapped.encode(),stdout=subprocess.DEVNULL,check=True)
            print("R3 in-memory I1 + I2 + V1 + C03, GC3",g1,"V3",observer,
                  "map and motion reversible, I1 marker coverage/order and Rust parse OK")

if __name__=='__main__':
    verify()
