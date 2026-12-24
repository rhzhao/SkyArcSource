"""R8 I2/I1/C03 composition with G1 R5 and V1/V3 R6. Nothing in D/work is touched."""
from pathlib import Path
import runpy
import tempfile
import subprocess
from unittest.mock import patch as mock
import patch as P, motion_patch as T, map_patch as M, use_patch as U, cause_patch as A
from selftest import HERE,S,FMT

J=P.D/'jobs'
def peer(group,name):
    root=J/group/({'01':'R8','05':'R6','02':'R5'}[group])
    return runpy.run_path(str(root/name/'patch.py'))


def chain(exercise=None):
    v1=peer('05','V1')
    v3=peer('05','V3')
    i1=peer('01','I1')
    c=peer('01','C03')
    g=peer('02','G1')
    files={p.name:p.read_text() for p in (S/P.APPLE).glob('*.rs')}
    files['trial.rs']=P.trial(files['trial.rs'])
    for file,source in v1['plan'](S).items():
        files[file.name]=source
    files['render.rs']=P.render(files['render.rs'])
    before_i1=files.copy()
    for name in ('mod.rs','host.rs','render.rs'):
        files[name]=i1['hooks_source'](name,files[name],False)
    base=files.copy()
    for rel,old,new in c['_edits']():
        if rel.startswith(P.APPLE):
            name=Path(rel).name
            files[name]=P.sub(files[name],old,new)
    for rel,tail in c['_appends']():
        files[Path(rel).name]+=tail
    assert 'use_submitted(' in files['lab218.rs'] and 'static THIS_GEN:' in files['lab218.rs']
    def gp(src):
        return g['host_sources'](src,g3=True,gc3=True)
    def refused(fn,*args):
        try:
            fn(*args)
        except (RuntimeError,ValueError):
            return
        raise AssertionError('Unexpected acceptance')
    anchor='            post: make(d, &post, "vs", "fs", false)?,\n        })'
    refused(gp,dict(files,**{'pipeline.rs':P.sub(files['pipeline.rs'],anchor,anchor.replace('post:', 'post :'))}))
    # G1 and V3 only expose forward transforms. Reject changes to either
    # endpoint, then restore the exact saved inputs of that layer in memory.
    def restore(result,old,new):
        if result!=new:
            raise ValueError('changed layered source')
        return dict(old)
    for g1,v in [(False,False),(True,False),(True,True),(False,True)]:
        before_v=gp(files) if g1 else files.copy()
        if g1:
            refused(gp,before_v)
        mix=before_v.copy()
        if v:
            additions,changed=v3['prepare'](mix.__getitem__)
            mix.update(changed)
            mix.update(additions)
        else:
            mix['mod.rs']=v1['finish_hook'](mix['mod.rs'],mix['trial.rs'])
        mod=mix['mod.rs']
        assert mod.index('geometry::v219::finish()')<mod.index('lab218::trial_closed()')
        if v:
            assert mod.index('finalize_v3(')<mod.index('lab218::trial_closed()')
        calls=sum(x.count('lab218::close_part(')+x.count('lab218::close_part_artifacts(') for x in mix.values())
        assert calls==1+int(v) and mod.count('lab218::trial_closed(')==1
        assert mod.index('geometry::v219::finish()')<mod.index('lab218::close_part("V1", v1_ok)')<mod.index('lab218::trial_closed()')
        if v:
            assert mod.index('lab218::close_part("V1", v1_ok)')<mod.index('self.gpu.finalize_v3(v1_ok)')
            assert mix['render.rs'].index('V219 closed')<mix['render.rs'].index('lab218::close_part("V3", valid)')
        else:
            assert mod.index('lab218::close_part("V1", v1_ok)')<mod.index('V219 closed')<mod.index('lab218::trial_closed()')
        assert v1['check_grace'](mix['trial.rs'])==800
        print('R6 V1 + optional V3 registered call sites',calls,'confirmed before R8 C03 closure')
        if exercise and not g1:
            exercise(mix,v)
        original=mix.copy()
        use=U.transform(mix['render.rs'])
        assert U.transform(use,True)==mix['render.rs']
        subprocess.run([FMT,'--edition','2021','--emit','stdout'],input=use,text=True,
                       stdout=subprocess.DEVNULL,check=True)
        refused(U.transform,use)
        refused(M.transform,P.RENDER,use)
        for key in ('addPresentedHandler:', 'addCompletedHandler:'):
            assert use.count(key)==mix['render.rs'].count(key)+1
        refused(restore,dict(mix,drift='x'),before_v,original)
        for order in [(T,M),(M,T)]:
            for module in order:
                if module==T:
                    mix['trial.rs']=T.transform(mix['trial.rs'])
                else:
                    for name in M.FILES[:-1]:
                        k=Path(name).name
                        mix[k]=M.transform(name,mix[k])
            unbound=mix['render.rs']
            mix['render.rs']=A.transform(unbound)
            refused(A.transform,mix['render.rs'])
            for key in ('addPresentedHandler:', 'addCompletedHandler:'):
                assert mix['render.rs'].count(key)==unbound.count(key)
            refused(U.transform,mix['render.rs'])
            for name in ['lab218.rs','scene.rs','pipeline.rs','trial.rs','render.rs','host.rs','geometry.rs','inputs.rs','notes.rs']:
                src=mix[name]
                subprocess.run([FMT,'--edition','2021','--emit','stdout'],input=src,text=True,
                               stdout=subprocess.DEVNULL,check=True)
                for token in ('cmd.commit();','cmd.present_drawable(drawable);','cmd.wait_until_completed();',
                              '.request_redraw(','.draw_primitives(','.get_bytes(','.copy_from_texture('):
                    assert src.count(token)==original[name].count(token), (name,token)
            mix['render.rs']=A.transform(mix['render.rs'],True)
            for module in reversed(order):
                if module==T:
                    mix['trial.rs']=T.transform(mix['trial.rs'],True)
                else:
                    for name in M.FILES[:-1]:
                        k=Path(name).name
                        mix[k]=M.transform(name,mix[k],True)
            assert mix==original
        clean=restore(mix,before_v,original)
        clean=restore(clean,files,gp(files) if g1 else files)
        assert clean==files
        print('R8 I2/I1/C03, G1 R5 GC3',g1,'V3',v,'both motion/map orders parse and reverse, unchanged draw/commit/wait/redraw/readback sites')

    for rel,tail in c['_appends']():
        k=Path(rel).name
        assert files[k].endswith(tail)
        files[k]=files[k][:-len(tail)]
    for rel,old,new in reversed(c['_edits']()):
        if rel.startswith(P.APPLE):
            k=Path(rel).name
            files[k]=P.sub(files[k],new,old)
    assert files==base
    for name in ('mod.rs','host.rs','render.rs'):
        files[name]=i1['hooks_source'](name,files[name],True)
    assert files==before_i1
    print('R8 C03 and I1 hooks reverse exactly. G1 and V via guarded prior snapshots. Duplicate, drift rejected.')


def rollback():
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp,mock.object(P,'D',Path(tmp)):
        root=Path(tmp)/'work'/'private'
        for name in (*P.FILES,P.RENDER):
            if name==P.METER:continue
            for base in (root,Path(tmp)/'baseline/src218'):
                (base/name).parent.mkdir(parents=True,exist_ok=True)
                (base/name).write_bytes((S/name).read_bytes())
        def fail(path,text):
            nonlocal count
            count+=1
            if count==at:
                raise OSError('mock write failure')
            orig(path,text)
        orig=P.atomic_write
        for at in range(1,len(P.FILES)+1):
            count=0
            with mock.object(P,'atomic_write',fail):
                try:
                    P.apply(root)
                except OSError:
                    pass
                else:
                    raise AssertionError('Missing write failure')
            for name in P.FILES:
                if name==P.METER: assert not (root/name).exists()
                else: assert (root/name).read_bytes()==(S/name).read_bytes()
        P.apply(root)
        trial=root/P.TRIAL
        trial.write_text(T.transform(trial.read_text()))
        P.apply_hooks(root)
        P.apply_hooks(root)
        code=(root/P.RENDER).read_text()
        for token in P.HOOK_MARKERS[P.RENDER]:
            for replacement in ('',token+token):
                (root/P.RENDER).write_text(code.replace(token,replacement))
                try:
                    P.apply_hooks(root)
                except ValueError:
                    pass
                else:
                    raise AssertionError('Incomplete hook accepted')
        print('Rollback at all five write positions, motion before hook, partial/duplicate submission and postcommit rejection OK')


if __name__=='__main__':
    rollback()
    from close_cpu import exercise
    chain(exercise)
