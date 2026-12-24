"""Static composition of R5 transforms. Nothing in D/work is touched."""
from pathlib import Path
import runpy
import tempfile
import subprocess
from unittest.mock import patch as mock
import patch as P, motion_patch as T, map_patch as M
from selftest import HERE,S,FMT

J=P.D/'jobs'
def peer(group,name):
    return runpy.run_path(str(J/group/('R5' if group!='02' else 'R4')/name/'patch.py'))


def chain():
    v1=peer('05','V1')
    v3=peer('05','V3')
    i1=peer('01','I1')
    c=peer('01','C03')
    g=peer('02','G1')
    files={p.name:p.read_text() for p in (S/P.APPLE).glob('*.rs')}
    files['trial.rs']=P.trial(files['trial.rs'])
    for file,source in v1['plan'](S).items():
        files[file.name]=source
    for rel,old,new in c['_edits']():
        if rel.startswith(P.APPLE):
            name=Path(rel).name
            files[name]=P.sub(files[name],old,new)
    for rel,tail in c['_appends']():
        files[Path(rel).name]+='\n'+tail
    files['render.rs']=P.render(files['render.rs'])
    for name in ('mod.rs','host.rs','render.rs'):
        files[name]=i1['hooks_source'](name,files[name],False)
    for g1,v in [(False,False),(True,False),(True,True),(False,True)]:
        mix=g['host_sources'](files) if g1 else files.copy()
        if v:
            additions,changed=v3['prepare'](mix.__getitem__)
            mix.update(changed)
            mix.update(additions)
        else:
            mix['mod.rs']=v1['finish_hook'](mix['mod.rs'])
        mod=mix['mod.rs']
        assert mod.index('geometry::v219::finish()')<mod.index('lab218::trial_closed()')
        if v:
            assert mod.index('finalize_v3(')<mod.index('lab218::trial_closed()')
        calls=sum(x.count('lab218::close_part(')+x.count('lab218::close_part_artifacts(') for x in mix.values())
        print('Public finish order, V3',v,'registered call sites',calls,
              '(unregistered => collection must fail)' if not calls else '(check names separately)')
        original=mix.copy()
        for order in [(T,M),(M,T)]:
            for module in order:
                if module==T:
                    mix['trial.rs']=T.transform(mix['trial.rs'])
                else:
                    for name in M.FILES[:-1]:
                        k=Path(name).name
                        mix[k]=M.transform(name,mix[k])
            for name in ['trial.rs','render.rs','host.rs','geometry.rs','inputs.rs','notes.rs']:
                src=mix[name]
                subprocess.run([FMT,'--edition','2021','--emit','stdout'],input=src,text=True,
                               stdout=subprocess.DEVNULL,check=True)
                for token in ('cmd.commit();','cmd.present_drawable(drawable);','cmd.wait_until_completed();',
                              '.request_redraw(','.draw_primitives(','.get_bytes(','.copy_from_texture('):
                    assert src.count(token)==original[name].count(token), (name,token)
            for module in reversed(order):
                if module==T:
                    mix['trial.rs']=T.transform(mix['trial.rs'],True)
                else:
                    for name in M.FILES[:-1]:
                        k=Path(name).name
                        mix[k]=M.transform(name,mix[k],True)
            assert mix==original
        print('R5 I2/I1/V1/C03, G1',g1,'V3',v,'both motion/map orders parse and reverse, unchanged draw/commit/wait/redraw/readback sites')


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
    chain()
