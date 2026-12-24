"""Static assembly of I1 interfaces. All source changes are in memory."""
from pathlib import Path
import re
import runpy
import subprocess
import patch
from selfcheck import check, BIN

JOBS=patch.D/'jobs'
def peer(name):
    return runpy.run_path(str(JOBS/name))


def verify(probe=None,revision=5):
    check(type(revision) is int and revision in (5,6),'unknown C03 revision')
    i2=peer('01/R6/I2/patch.py')
    mapping=peer('01/R6/I2/map_patch.py')
    motion=peer('01/R6/I2/motion_patch.py')
    c03=(runpy.run_path(str(patch.D/'reviews/R5/01/input/C03/patch.py'))
         if revision==5 else peer('01/R6/C03/patch.py'))
    v1=peer('05/R6/V1/patch.py')
    v3=peer('05/R6/V3/patch.py')
    gp=peer('02/R5/G1/patch.py')
    files={p.name:p.read_text() for p in (patch.D/'baseline/src218'/patch.APPLE).glob('*.rs')}
    files['trial.rs']=i2['trial'](files['trial.rs'])
    files['ui.rs']=patch.transform('ui.rs',files['ui.rs'])
    for rel,data in v1['plan'](patch.D/'baseline/src218').items():
        files[rel.name]=data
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
        try:
            base=gp['host_sources'](files,g3=True,gc3=True) if g1 else files
        except ValueError as error:
            # This optional combination is separate from the required C03 R5 path.
            # Preserve the refusal. Do not substitute a renamed or fuzzy anchor.
            if not (g1 and revision==6 and 'GP219 anchor count 0' in str(error)
                    and 'post: make(' in str(error)):
                raise
            print('BLOCKED C03 R6 + G1 R5: both V3 variants excluded,',error)
            continue
        for observer in (False,True):
            mix=base.copy()
            if observer:
                extras,changes=v3['prepare'](mix.__getitem__)
                mix.update(extras)
                mix.update(changes)
            else:
                mix['mod.rs']=v1['finish_hook'](mix['mod.rs'], mix['trial.rs'])
            mod=mix['mod.rs']
            check(mod.index('geometry::v219::finish()') < mod.index('lab218::trial_closed()'), 'V1 finish order')
            if observer:
                check(mod.index('finalize_v3(') < mod.index('lab218::trial_closed()'), 'V3 finish order')
            # Diagnostic only. Order is necessary, never sufficient for acceptance.
            calls = sum(len(re.findall(r'\blab218::close_part(?:_artifacts)?\s*\(', body))
                        for name, body in mix.items() if name != 'lab218.rs')
            check(calls==1+int(observer),'missing or duplicate V registration')
            check(mod.count('lab218::trial_closed();')==1 and mod.count('lab218::close_part("V1", v1_ok);')==1
                  and mod.index('geometry::v219::finish()') < mod.index('lab218::close_part("V1"')
                  < mod.index('lab218::trial_closed();'),'V1 registration order')
            if observer:
                render=mix['render.rs']
                check(mod.index('lab218::close_part("V1"')<mod.index('finalize_v3('),'joint V1 order')
                check(render.index('probe.publish(v1_ok)') < render.index('V219 closed valid=')
                      < render.index('lab218::close_part("V3", valid);'),'V3 registration order')
            else:
                check(mod.index('lab218::close_part("V1"') < mod.index('V219 closed valid=')
                      < mod.index('lab218::trial_closed();'),'standalone close order')
            if probe and not g1:
                probe(mix,observer,revision)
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
            print(f"R6 in-memory I1 + I2 + V1 + C03 R{revision}, R5 G1 GC3",g1,"V3",observer,
                  "map and motion reversible, I1 marker coverage/order and Rust parse OK",
                  "literal lab218::close_part[_artifacts] sites", calls, "acceptance=unchecked")

if __name__=='__main__':
    verify()
