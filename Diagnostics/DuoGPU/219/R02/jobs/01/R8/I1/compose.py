"""Static assembly of I1 interfaces. Memory and author-local preflight only."""
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import patch
from selfcheck import HERE, check, rejected, BIN

JOBS=patch.D/'jobs'
def peer(name):
    return runpy.run_path(str(JOBS/name))


def c03_plan(c03, files):
    # Read-only preflight against an isolated subset. No public apply/revert.
    with tempfile.TemporaryDirectory(dir=HERE/'tmp',prefix='plan-check-') as tmp:
        root=Path(tmp)
        keys={r for r,*_ in c03['_edits']()+c03['_appends']()}
        for rel in keys:
            p=root/rel
            p.parent.mkdir(exist_ok=True,parents=True)
            p.write_text(files[p.name] if p.parent==root/patch.APPLE else
                         (patch.D/'baseline/src218'/rel).read_text())
        previous={root/r:(root/r).read_text() for r in keys}
        forward=c03['_plan'](root,True)
        for p,s in forward.items():
            p.write_text(s)
        try:
            c03['_plan'](root,True)
        except RuntimeError:
            pass
        else:
            raise AssertionError('duplicate C03 accepted')
        check(c03['_plan'](root,False)==previous,'C03 preflight reverse')
        return {**files,**{p.name:s for p,s in forward.items() if p.parent==root/patch.APPLE}}


def delta(before,after):
    # V1/V3/G1 expose forward transforms only. Keep just the changed spans
    # and verify exact input identity, without calling a foreign installer.
    from os.path import commonprefix
    edits={}
    for name,new in after.items():
        if name not in before:
            edits[name]=(0,None,new)
        elif new!=before[name]:
            old=before[name]
            i=len(commonprefix([old,new]))
            j=len(commonprefix([old[i:][::-1],new[i:][::-1]]))
            edits[name]=(i,old[i:len(old)-j],new[i:len(new)-j])
    check(edits and before.keys()<=after.keys(),'empty or unsupported transform')
    def restore(view):
        if view!=after:
            raise ValueError('modified output of selected layer')
        restored=view.copy()
        for name,(offset,old,new) in edits.items():
            text=restored[name]
            check(text[offset:offset+len(new)]==new,'reverse span '+name)
            if old is None:
                del restored[name]
            else:
                restored[name]=text[:offset]+old+text[offset+len(new):]
        return restored
    changed=next(iter(edits))
    rejected(restore,{**after,changed:after[changed]+' '})
    check(restore(after)==before,'reverse delta mismatch')
    return restore


def parse(source):
    subprocess.run([BIN/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout'],
                   input=source.encode(),stdout=subprocess.DEVNULL,check=True)


def host_text(i2,source,g1,observer):
    # Text transforms only. Do not invoke a collector.
    v3=peer('05/R6/V3/host_hooks.py')
    gp=peer('02/R5/G1/host_hooks.py')
    ledger=peer('01/R8/I2/ledger_patch.py')
    nora,flight=(i2['transform'](name,(source/name).read_text())
                 for name in (i2['NORA'],i2['FLIGHT']))
    if observer:
        nora,flight=v3['forward'](nora,flight)
        rejected(v3['forward'],nora,flight)
    if g1:
        nora,flight=gp['forward'](nora,flight)
        rejected(gp['forward'],nora,flight)
    guarded=ledger['after_flush'](flight,c03=6)
    check(guarded.count('def ledger_receipt(')==1 and guarded.count('opts.v3_c03_revision=6')==1,
          'single host guard')
    check(ledger['transform'](guarded,True,c03=6)==flight,'host ledger inverse')
    rejected(ledger['after_flush'],guarded)
    compile(nora,i2['NORA'],'exec')
    compile(guarded,i2['FLIGHT'],'exec')


def verify(probe=None,revision=8):
    check(type(revision) is int and revision in (6,8),'unknown C03 revision')
    i2=peer('01/R8/I2/patch.py')
    mapping=peer('01/R8/I2/map_patch.py')
    motion=peer('01/R8/I2/motion_patch.py')
    use=peer('01/R8/I2/use_patch.py')
    c03=(runpy.run_path(str(patch.D/'reviews/R6/01/input/C03/patch.py'))
         if revision==6 else peer('01/R8/C03/patch.py'))
    v1=peer('05/R6/V1/patch.py')
    v3=peer('05/R6/V3/patch.py')
    gp=peer('02/R5/G1/patch.py')
    source=patch.D/'baseline/src218'
    original={p.name:p.read_text() for p in (source/patch.APPLE).glob('*.rs')}
    files=original.copy()
    files['trial.rs']=i2['transform'](i2['TRIAL'],files['trial.rs'])
    files['ui.rs']=patch.transform('ui.rs',files['ui.rs'])
    files.update({k:v.decode() for k,v in patch.payload().items()})
    undo_private=delta(original,files)
    v1['check_grace'](files['trial.rs'])
    first={**files,**{rel.name:data for rel,data in v1['plan'](source).items()}}
    undo_v1=delta(files,first)
    hooks=first.copy()
    hooks['render.rs']=i2['render'](first['render.rs'])
    keys=('mod.rs','host.rs','render.rs')
    for name in keys:
        hooks[name]=patch.hooks_source(name,hooks[name],False)
    prepared=c03_plan(c03,hooks)
    undo_c03=delta(hooks,prepared)
    anchor='            post: make(d, &post, "vs", "fs", false)?,\n        })'
    if revision==6:
        try:
            gp['host_sources'](prepared,g3=True,gc3=True)
        except ValueError as error:
            check('GP219 anchor count 0' in str(error) and 'post: make(' in str(error),
                  'wrong R6 negative control')
            print('NEGATIVE C03 R6 + G1 R5 rejected at exact post anchor')
            return
        raise AssertionError('R6 negative control did not reproduce')
    check(prepared['pipeline.rs'].count(anchor)==1,'post anchor lost')
    for modified in ('',anchor+anchor):
        drift={**prepared,'pipeline.rs':prepared['pipeline.rs'].replace(anchor,modified)}
        rejected(gp['host_sources'],drift,True,True)
    for g1 in (False,True):
        base=gp['host_sources'](prepared,g3=True,gc3=True) if g1 else prepared
        if g1:
            rejected(gp['host_sources'],base,True,True)
            undo_gp=delta(prepared,base)
        for observer in (False,True):
            host_text(i2,source,g1,observer)
            mix=base.copy()
            if observer:
                extras,changes=v3['prepare'](mix.__getitem__)
                mix.update(extras)
                mix.update(changes)
                rejected(v3['prepare'],mix.__getitem__)
            else:
                mix['mod.rs']=v1['finish_hook'](mix['mod.rs'], mix['trial.rs'])
                rejected(v1['finish_hook'],mix['mod.rs'],mix['trial.rs'])
            undo_finish=delta(base,mix)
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
                rel=str(patch.APPLE/name)
                for marker in patch.HOOK_MARKERS[rel]:
                    check(mix[name].count(marker)==1,marker)
            for name in ('mod.rs','host.rs','render.rs','pipeline.rs','scene.rs','lab218.rs'):
                parse(mix[name])
            for mapped in (False,True):
                view=mix.copy()
                if mapped:
                    for rel in mapping['EDITS']:
                        key=Path(rel).name
                        view[key]=mapping['transform'](rel,mix[key])
                s=view['render.rs']
                for marker in patch.HOOK_MARKERS[i2['RENDER']]+i2['HOOK_MARKERS'][i2['RENDER']]:
                    check(s.count(marker)==1,'marker drift '+marker)
                check(s.index('notice.attach(drawable, out);')<s.index('cmd.present_drawable(drawable);')
                      <s.index('cmd.commit();',s.index('cmd.present_drawable(drawable);')),'presentation order')
                # The released meter sources must not include a use/cause
                # producer. These transforms are only checked on scratch text.
                check('use_ticket219::' not in s and 'map_cut219::built()' not in s,
                      'diagnostic producer leaked into meter')
                if mapped:
                    rejected(use['transform'],s)
                    for rel in mapping['EDITS']:
                        key=Path(rel).name
                        view[key]=mapping['transform'](rel,view[key],True)
                else:
                    # Compare the iOS render boundary before and after I1.
                    # Exercise use only after stripping the meter hooks.
                    bare=patch.hooks_source('render.rs',s,True)
                    observed=use['transform'](bare)
                    check(use['transform'](observed,True)==bare,'use source inverse')
                    rejected(use['transform'],observed)
                    rejected(mapping['transform'],mapping['RENDER'],observed)
                    parse(observed)
                    for marker in i2['HOOK_MARKERS'][i2['RENDER']]:
                        check(observed.count(marker)==1,'use split I2 block '+marker)
                    check('notice.attach(' not in observed and 'meter_notice:' not in observed,
                          'meter receipt in isolated observation')
                    check(observed.index('scene.display_queue(&self.q);') <
                          observed.index('super::lab218::installed(_build219);'),'install ordering')
                    check(observed.index('t.committed219();') < observed.index('ticket.submitted();'),
                          'submit before original I2 block')
                    for token in ('use_completed(', 'use_presented(', 'use_submitted('):
                        check(token in observed and 'fn '+token in mix['lab218.rs'],'use API '+token)
                parse(s)
                check(view==mix,'map reverse')
            restored=undo_finish(mix)
            if g1:
                restored=undo_gp(restored)
            restored=undo_c03(restored)
            for name in keys:
                restored[name]=patch.hooks_source(name,restored[name],True)
            check(restored['render.rs']==i2['render'](first['render.rs']),'I2 hook altered')
            restored['render.rs']=i2['sub'](restored['render.rs'],i2['HOOK_MARKERS'][i2['RENDER']][-1],
                                            '        cmd.present_drawable(drawable);\n        cmd.commit();')
            check(restored==first and undo_private(undo_v1(restored))==original,'Apple source reverse')
            print('R8 I2 + I1 + V1 R6 + C03 R8 + G1 R5 GC3',g1,'V3 R6',observer,
                  'Apple source deltas reversed, drift and duplicate controls OK, map/motion inverse, use text isolated, use+map rejected both orders,',
                  'host guard + syntax + I1 markers OK, literal close_part sites',calls,'acceptance=unchecked')


if __name__=='__main__':
    verify(revision=6)
    verify()
