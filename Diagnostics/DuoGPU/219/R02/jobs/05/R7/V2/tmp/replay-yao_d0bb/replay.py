"""Rebuild the V2 offline sources, without overlaying anyone's checkout."""
import difflib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import pins
from pins import J,OLD

SAME=('patch.py','hiz219.rs','hiz219.metal','hiz_math.rs','interface.sha256','ref_core.rs',
      'ref_indirect.rs','soft219.rs','batches219.rs','batch_test.rs','side219.rs','archive-v1.csv',
      'block_test.rs','blocks219.rs','rollback_test.py','costs.py','costs.csv','minimal.patch',
      'binding219.rs','binding_test.rs','companion.rs','companion_test.rs','endpoint.rs.in')
CHANGES=('chain.py','pins.py','check.py','pin_test.py','collector_profile.py','endpoint.py',
         'record_test.py','g5.py','matrix.py','cpu_test.rs','replay.py','api.md','impact.csv',
         'partners.sha256','review-inputs.sha256','compat.sha256','cohort.sha256',
         'minimal-c7-gp.patch','minimal-c7-off.patch')
# Versioned dependencies are copied by exact hash, not duplicated inside the patch.
def delta():
    result=[]
    for n in CHANGES:
        src=OLD/'V2'/n
        old=src.read_text() if src.is_file() else ''
        result.extend(difflib.unified_diff(old.splitlines(True),(J/n).read_text().splitlines(True),
                      fromfile='a/'+n if old else '/dev/null',tofile='b/'+n))
    return ''.join(result).encode()

def replay():
    if not __debug__ or not sys.dont_write_bytecode:
        raise RuntimeError('use python3 -Bu replay.py')
    pins.verify()
    tmp=J/'tmp'
    tmp.mkdir(exist_ok=True)
    assert tmp.resolve(strict=True)==tmp
    os.environ['TMPDIR']=str(tmp)
    out=Path(tempfile.mkdtemp(prefix='replay-',dir=tmp))
    for name in SAME+CHANGES:
        parent=OLD/'V2'/name
        if parent.is_file():
            (out/name).write_bytes(parent.read_bytes())
    patch=delta()
    assert (J/'from-r6.patch').read_bytes()==patch
    subprocess.run(['/usr/bin/patch','-p1','-F','0','-f'],input=patch,cwd=out,check=True)
    refs=[*pins.read(J/'compat.sha256'),*('cohort/'+n for n in pins.read(J/'cohort.sha256'))]
    for name in refs:
        dest=out/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes((J/name).read_bytes())
    names=set(SAME+CHANGES)|set(refs)
    assert names=={str(f.relative_to(out)) for f in out.rglob('*') if f.is_file()}
    for name in names:
        assert (J/name).read_bytes()==(out/name).read_bytes(),name
    subprocess.run([sys.executable,'-B','-c','import pins; pins.verify()'],cwd=out,check=True)
    print('PASS R6 to R7 offline, byte-exact',len(names),'files, changes',len(CHANGES),'at',out)
if __name__=='__main__':
    replay()
