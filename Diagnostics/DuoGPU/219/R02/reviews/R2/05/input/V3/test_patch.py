"""Replay minimal text deltas only, on fixtures below this job's tmp directory."""
from pathlib import Path
import subprocess
import tempfile
import patch
import static_check as sc


def replay(vb):
    base=sc.before(vb)
    added,changed=patch.prepare(base.__getitem__,vb)
    root=Path(tempfile.mkdtemp(dir=sc.OUT,prefix='apply-vb-' if vb else 'apply-va-'))
    folder=root/'graphics/src/apple'
    folder.mkdir(parents=True)
    for name in changed:
        (folder/name).write_text(base[name])
    delta=patch.HERE/('minimal-vb.patch' if vb else 'minimal.patch')
    subprocess.run(['patch','-s','-p1','-i',str(delta)],cwd=root,check=True,stdin=subprocess.DEVNULL)
    assert {p.name:p.read_text() for p in folder.iterdir()}=={**added,**changed}
    for changed_name,key in [('geometry.rs','witness_indices219'),('trial.rs','cmd.wait_until_completed();'),
                             ('pipeline.rs','"facade_vs", "facade_fs"'),('v219.rs','compact_parents'),
                             ('scene.rs','z.set_depth_write_enabled(write);')]:
        files=dict(base)
        assert key in files[changed_name],changed_name
        files[changed_name]=files[changed_name].replace(key,'_broken_')
        try:
            patch.prepare(files.__getitem__,vb)
        except ValueError:
            pass
        else:
            raise AssertionError('accepted stale dependency '+changed_name)
    print(delta.name,'applies byte-for-byte, stale dependencies rejected')


if __name__=='__main__':
    replay(False)
    replay(True)
