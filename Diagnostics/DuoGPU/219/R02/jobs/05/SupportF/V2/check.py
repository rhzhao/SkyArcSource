"""Run with python3 -Bu check.py. All test writes go to this task's tmp."""
from pathlib import Path
import csv
import difflib
import os
import subprocess
import sys
import tempfile
import patch
import replay

D,W=patch.D,patch.HERE
RUST=Path((D/'baseline/src218/.local/rust-home').read_text().strip())/'rustup/toolchains/stable-aarch64-apple-darwin/bin'

def overlay(out):
    data=(W/'admission.rs').read_text()
    diff=''.join(difflib.unified_diff([],data.splitlines(keepends=True),fromfile='/dev/null',tofile='b/'+str(patch.TARGET)))
    delta=out/'minimal.patch'
    delta.write_text(diff)
    if (W/delta.name).exists():
        assert delta.read_bytes()==(W/delta.name).read_bytes()
    root=out/'work'/'isolated'
    apple=root/patch.TARGET.parent
    apple.mkdir(parents=True)
    (apple/'geometry.rs').write_bytes((replay.PROOF/'src'/patch.TARGET.parent/'geometry.rs').read_bytes())
    orig=patch.D
    try:
        patch.D=out
        patch.apply(root)
        try:
            patch.apply(root)
        except FileExistsError:
            pass
        else:
            raise AssertionError('duplicate')
        assert (root/patch.TARGET).read_bytes()==data.encode()
    finally:
        patch.D=orig
    clone=out/'delta'
    (clone/patch.TARGET.parent).mkdir(parents=True)
    subprocess.run(['/usr/bin/patch','-p1','-F','0','-f','-i',delta],cwd=clone,check=True)
    assert (clone/patch.TARGET).read_bytes()==data.encode()
    print('private script overlay, duplicate rejection and zero-fuzz patch replay OK')

def corruption():
    inputs=replay.rows(replay.SCREEN/'runs.csv')
    r=next(r for r in inputs if r['block']=='ns1')
    original={v['window']:v for v in replay.rows(replay.ENTRY/'windows.csv') if v['run']==r['run']}
    records=[v for v in replay.rows(replay.SCREEN/'worst.csv') if v['run']==r['run']]
    for i in range(8):
        ws={k:v.copy() for k,v in original.items()}
        raw=[v.copy() for v in records]
        if i==0: raw[1]['serial']=raw[0]['serial']
        if i==1: raw[2]['bytes']='0'
        if i==2: raw[1]['show']=raw[1]['window_open_tick']
        if i==3: ws['opening']['first']='1'
        if i==4: ws['entry']['charged']='4'
        if i==5: ws['opening']['charged']=str(int(ws['opening']['charged'])+4)
        if i==6: raw[1]['uploads']='0'
        if i==7: raw.pop()
        try:
            replay.reconstruct(r,ws,raw)
        except AssertionError:
            continue
        raise AssertionError(i)
    print('8 corrupted anonymous fixtures rejected')

def check():
    assert __debug__ and sys.dont_write_bytecode
    (W/'tmp').mkdir(exist_ok=True)
    os.environ['TMPDIR']=str(W/'tmp')
    out=Path(tempfile.mkdtemp(dir=W/'tmp'))
    print('artifacts',out)
    subprocess.run([RUST/'rustfmt','--check','--edition=2021','admission.rs','tests.rs','bounds.rs'],cwd=W,check=True)
    for source in ['tests','bounds']:
        cmd=[RUST/'rustc','--edition=2021','-Dwarnings',W/(source+'.rs'),'-o',out/source]
        if source=='tests':cmd.append('--test')
        subprocess.run(cmd,cwd=out,check=True)
    text=subprocess.check_output([out/'tests','--test-threads=1'],text=True)
    assert '7 passed; 0 failed' in text
    print(text.split('; finished in')[0])
    replay.replay(out,out/'bounds')
    corruption()
    overlay(out)
    for n in ['pairs.csv','rows.csv','windows.csv']:
        if (W/n).exists():assert (W/n).read_bytes()==(out/n).read_bytes()
    for row in replay.rows(out/'windows.csv'):
        if row['window'] in ('dome','opening','worst'):
            print(' '.join(f'{k}={v}' for k,v in row.items() if v))
    print('PASS offline CPU only')
if __name__=='__main__':
    check()
