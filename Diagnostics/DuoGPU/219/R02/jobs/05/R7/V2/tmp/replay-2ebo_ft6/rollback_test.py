"""Inject a failure at each public file transition in a private scratch clone."""
import os
from pathlib import Path
from unittest.mock import patch as mock
import patch

def snapshot(apple):
    return {p.name:(p.stat().st_ino,p.stat().st_nlink,p.read_bytes()) for p in apple.iterdir()}

def exercise(demo,action,names):
    apple=demo/patch.APPLE
    original=snapshot(apple)
    link,replace=os.link,Path.replace
    for name in names:
        for after in (False,True):
            def inject(fn):
                def run(path,dest,*args,**kwargs):
                    if Path(dest) != apple/name:
                        return fn(path,dest,*args,**kwargs)
                    if after:
                        fn(path,dest,*args,**kwargs)
                    raise OSError('injected '+name)
                return run
            with mock.object(os,'link',inject(link)),mock.object(Path,'replace',inject(replace)):
                try:
                    action(demo)
                except OSError as exc:
                    assert str(exc)=='injected '+name
                else:
                    raise AssertionError('missed injection')
            assert snapshot(apple)==original
    print('Rollback before and after each publication:',action.__name__,len(names)*2,'restored bytes, inodes, links and directory contents')
