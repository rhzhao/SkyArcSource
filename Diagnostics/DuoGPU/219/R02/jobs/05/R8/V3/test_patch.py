"""Replay minimal text deltas only, on fixtures below this job's tmp directory."""
from pathlib import Path
import subprocess
import tempfile
import patch
import merge_probe
import static_check as sc


def replay(vb,merge=False,edge=False,*,r7=False):
    dest=patch.HERE/'c03-r7' if r7 else patch.HERE
    base=sc.r7_base(vb) if r7 else sc.before(vb,edge)
    added,changed=merge_probe.prepare(base.__getitem__) if merge else patch.prepare(base.__getitem__,vb)
    root=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='apply-vb-' if vb else 'apply-va-'))
    folder=root/'graphics/src/apple'
    folder.mkdir(parents=True)
    for name in changed:
        (folder/name).write_text(base[name])
    delta=dest/('minimal-vb.patch' if vb else 'minimal-merge.patch' if merge else 'minimal.patch')
    subprocess.run(['patch','-s','-p1','-i',str(delta)],cwd=root,check=True,stdin=subprocess.DEVNULL)
    assert {p.name:p.read_text() for p in folder.iterdir()}=={**added,**changed}
    subprocess.run(['patch','-s','-R','-E','-p1','-i',str(delta)],cwd=root,check=True,stdin=subprocess.DEVNULL)
    assert {p.name:p.read_text() for p in folder.iterdir()}=={n:base[n] for n in changed}
    # Exercise a separate scoped copy. A conflicting final file must survive rollback.
    clone=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='private-'))
    folder=clone/'graphics/src/apple'
    folder.mkdir(parents=True)
    for n in set(changed)|{'c04b219.rs','trial.rs'}:
        (folder/n).write_text(base[n])
    deliver=merge_probe.apply if merge else patch.apply_vb if vb else patch.apply
    conflict=folder/'v3_close.rs'
    conflict.write_text('untouched')
    try:deliver(clone,r7=r7)
    except FileExistsError:pass
    else:raise AssertionError('overwrite')
    assert conflict.read_text()=='untouched' and not (folder/'v3.rs').exists()
    conflict.unlink()
    assert set(deliver(clone,r7=r7))==set(added)|set(changed)
    assert all((folder/n).read_text()==text for n,text in {**changed,**added}.items())
    for changed_name,key in [('geometry.rs','witness_indices219'),('trial.rs','cmd.wait_until_completed();'),
                             ('pipeline.rs','"facade_vs", "facade_fs"'),('v219.rs','parent_hash'),('v219.rs','verify_final219'),('c04b219.rs','table_short'),
                             ('render.rs','t.nora_stats = previous;'),('render.rs','V1 target failure'),
                             ('scene.rs','z.set_depth_write_enabled(write);')]:
        files=dict(base)
        assert key in files[changed_name],changed_name
        files[changed_name]=files[changed_name].replace(key,'_broken_')
        try:
            merge_probe.prepare(files.__getitem__) if merge else patch.prepare(files.__getitem__,vb)
        except ValueError:
            pass
        else:
            raise AssertionError('accepted stale dependency '+changed_name)
    print(delta.relative_to(patch.HERE),'forward and reverse byte-for-byte, stale dependencies rejected')


if __name__=='__main__':
    from package_patch import collector_sources
    for r7 in (False,True):
        dest=patch.HERE/'c03-r7' if r7 else patch.HERE
        before,after=collector_sources(c03=6 if r7 else 5)
        root=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='text-only-'))
        (root/'platform/Apple').mkdir(parents=True)
        for n,s in before.items():(root/n).write_text(s)
        for flags,expected in [([],after),(['-R'],before)]:
            subprocess.run(['patch','-s',*flags,'-p1','-i',str(dest/'collector.patch')],cwd=root,check=True,stdin=subprocess.DEVNULL)
            assert all((root/n).read_text()==s for n,s in expected.items())
        print('Collector text delta matches both I2 host strings in both directions, c03=',6 if r7 else 5)
        replay(False,r7=r7)
        replay(True,r7=r7)
        replay(False,True,r7=r7)
    for f in [patch.apply,patch.apply_vb,merge_probe.apply]:
        try:f(patch.HERE)
        except ValueError:pass
        else:raise AssertionError('write outside scratch')
    root=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='delta-'))
    delta=patch.HERE/'from-r7.patch'
    names=[line.split(' b/',1)[1] for line in delta.read_text().splitlines() if line.startswith('+++ b/')]
    for n in names:
        src=sc.PEER/'V3'/n
        (root/n).parent.mkdir(exist_ok=True)
        if src.exists():(root/n).write_bytes(src.read_bytes())
    subprocess.run(['patch','-s','-p1','-i',str(delta)],cwd=root,check=True,stdin=subprocess.DEVNULL)
    assert all((root/n).read_bytes()==(patch.HERE/n).read_bytes() for n in names)
    subprocess.run(['patch','-s','-R','-E','-p1','-i',str(delta)],cwd=root,check=True,stdin=subprocess.DEVNULL)
    for n in names:
        source=sc.PEER/'V3'/n
        assert (root/n).exists()==source.exists(),n
        if source.exists():assert (root/n).read_bytes()==source.read_bytes(),n
    print('R7 source delta matches in both directions',len(names),'files. All three entry points reject external writes.')
