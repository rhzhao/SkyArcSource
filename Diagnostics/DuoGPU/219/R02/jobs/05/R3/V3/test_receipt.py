"""Offline integration using I2's explicitly synthetic fixture. No GPU or capture."""
import json
import runpy
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch as replace

import static_check
from test_proof import Audit
import verify


def write_rows(file,header,rows):
    with file.open('x') as stream:
        print(header,file=stream)
        for row in rows:
            print(*row,sep=',',file=stream)


def check(vb,merge=False):
    with replace.dict(sys.modules,dict(patch=static_check.module(verify.i2_path().parent))):
        fixture=runpy.run_path(str(verify.i2_path().with_name('selftest.py')))
    meta,app,tables=fixture['fixture'](mode='nora-stages',period=1,q=1,arm='VO')
    src=Audit()
    src.setUp()
    src.empty_tail(652)
    for row,stats in zip(tables['route218.csv'],src.route):
        row.update(stats)
    root=Path(tempfile.mkdtemp(dir=static_check.OUT,prefix='synthetic-i2-'))
    data=root/'data'
    data.mkdir()
    for name,blob in fixture['virtual'](meta,app,tables).items():
        ((root if name=='run.json' else data)/name).write_bytes(blob)
    write_rows(data/'v3.frames.csv',verify.FRAMES,src.frames)
    write_rows(data/'v1.frames.csv',verify.V1,src.v1)
    write_rows(data/'v3.pages.csv',verify.PAGES,src.pages)
    write_rows(data/'v3.rows.csv',verify.ROWS,src.rows)
    write_rows(data/'v3.groups.csv',verify.GROUPS,src.groups)
    if merge:
        write_rows(data/'v3.merge.csv',verify.MERGE,(
            [i,0,1,2,0]+([0,1,2,6,101,0,3,0] if i<=651 else [0]*8)
            for i in range(1,691)))
    if vb: write_rows(data/'v3.vb.csv',verify.VB,src.vb)
    (data/'v3.seal').write_text(f'{"VB" if vb else "VM" if merge else "VO"},690,{meta["run"]}\n')
    receipt={str(p.relative_to(root)):verify.digest(p) for p in root.rglob('*') if p.is_file()}
    (root/'complete.json').write_text(json.dumps(dict(run=meta['run'],hashes=receipt)))
    print('synthetic fixture only',root,verify.verify(root,vb,merge=merge))
    if merge or vb:
        try: verify.verify(root)
        except ValueError as e: assert 'extraneous' in str(e), e
        else: raise AssertionError('secondary proof mislabeled VA')
    marker=data/'v3.invalid'
    marker.write_text('fixture interruption')
    try: verify.verify(root,vb,merge=merge,i2=verify.i2_path().parent)
    except ValueError as e: assert 'invalidated' in str(e)
    else: raise AssertionError('interrupted run accepted')
    marker.rename(root/'fixture-abort-marker')
    with (data/'v3.rows.csv').open('a') as stream:
        print('extra',file=stream)
    try: verify.verify(root,vb,merge=merge)
    except ValueError as e:
        assert 'receipt mismatch' in str(e), e
        print('Rejected appended row as expected')
    else: raise AssertionError('mixed export accepted')


if __name__=='__main__':
    check(False)
    check(True)
    check(False,True)
