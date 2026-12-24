"""Byte-exact replay of the offline delta in a new private directory."""
import difflib
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import pins
from pins import J, PEERS

# Reference copies are not duplicated inside the patch.
REFS = {'ref_core.rs':'V3/v3_core.rs','ref_indirect.rs':'V3/indirect.rs'}
SAME = ('patch.py','interface.sha256','hiz219.rs','hiz219.metal','hiz_math.rs',
        'side219.rs','soft219.rs','blocks219.rs','block_test.rs','cpu_test.rs',
        'rollback_test.py','costs.py','costs.csv','minimal.patch')
CHANGES = ('batch_test.rs','batches219.rs','chain.py','check.py','partners.sha256',
           'review-inputs.sha256','pins.py','binding219.rs','binding_test.rs')

def delta():
    lines = []
    for name in CHANGES:
        old = PEERS/'V2'/name
        before = old.read_text() if old.is_file() else ''
        lines.extend(difflib.unified_diff(before.splitlines(True),(J/name).read_text().splitlines(True),
                    fromfile='a/'+name if before else '/dev/null',tofile='b/'+name))
    return ''.join(lines).encode()

def replay():
    if not __debug__ or not sys.dont_write_bytecode:
        raise RuntimeError('use python3 -Bu replay.py')
    pins.verify()
    tmp = J/'tmp'
    tmp.mkdir(exist_ok=True)
    assert tmp.resolve(strict=True)==tmp
    os.environ['TMPDIR']=str(tmp)
    out = Path(tempfile.mkdtemp(prefix='offline-',dir=tmp))
    files = {n:'V2/'+n for n in (*SAME,*CHANGES)}
    files.update(REFS)
    for name, rel in files.items():
        if (PEERS/rel).is_file():
            (out/name).write_bytes((PEERS/rel).read_bytes())
    data = delta()
    assert data == (J/'from-r4.patch').read_bytes()
    subprocess.run(['/usr/bin/patch','-p1','-F','0','-f'],input=data,cwd=out,check=True)
    assert {f.name for f in out.iterdir()} == set(files)
    for name in files:
        assert (out/name).read_bytes()==(J/name).read_bytes(),name
    pins.verify()
    print('PASS R4 to R5 offline, byte-exact',len(files),'files, changed',len(CHANGES),'at',out)

if __name__=='__main__':
    replay()
