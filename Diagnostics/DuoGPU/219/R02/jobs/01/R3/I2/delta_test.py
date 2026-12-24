"""Reconstruct every delivered patch from expanded sources in an I2-only temporary tree."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
import patch as p
from snapshot import S,HERE


def files(root):
    return {k.relative_to(root):k.read_bytes() for k in root.rglob('*') if k.is_file()}


def check(target,delta,before):
    after=files(HERE/target)
    with TemporaryDirectory(dir=HERE/'tmp') as name:
        root=Path(name)
        for path in after:
            old=before/path
            if not old.is_file(): old=S/path
            if old.is_file():
                (root/path).parent.mkdir(exist_ok=True,parents=True)
                (root/path).write_bytes(old.read_bytes())
        for path in after:
            (root/path).parent.mkdir(exist_ok=True,parents=True)
        run(['patch','-f','-s','-p1','-i',str(HERE/delta)],cwd=root,check=True)
        assert files(root)==after,delta
        print(delta,len(after),'files identical')


if __name__=='__main__':
    old=HERE.parents[1]/'R2/I2'
    for target,delta,prior,change in (
        ('full','changes.patch',S,'r2-to-r3.diff'),
        ('opt-in','map.patch',HERE/'full','map-r2-to-r3.diff'),
        ('motion/full','motion/changes.patch',HERE/'full','motion/r2-to-r3.diff')):
        check(target,delta,prior)
        check(target,change,old/target)
