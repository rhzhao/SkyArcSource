"""Rebuild the V2 offline sources, without overlaying anyone's checkout."""
import difflib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import pins
from pins import J,PARENT

SAME=('patch.py','hiz219.rs','hiz219.metal','hiz_math.rs','interface.sha256','ref_core.rs',
      'ref_indirect.rs','soft219.rs','batches219.rs','batch_test.rs','side219.rs','archive-v1.csv',
      'block_test.rs','blocks219.rs','rollback_test.py','costs.py','costs.csv','minimal.patch',
      'binding219.rs','binding_test.rs','companion.rs','companion_test.rs','endpoint.rs.in',
      'chain.py','g5.py','matrix.py','cpu_test.rs','compat.sha256','cohort.sha256')
CHANGES=('pins.py','check.py','pin_test.py','collector_profile.py','endpoint.py','record_test.py',
         'replay.py','api.md','impact.csv','partners.sha256','review-inputs.sha256','take8.sha256',
         'child_test.py','offline_close.py','file_test.py','page_fixture.py','page_model.rs','page_test.rs.in')
GENERATED=('minimal-c7-gp.patch','minimal-c7-off.patch')
# Versioned dependencies are copied by exact hash, not duplicated inside the patch.
def delta():
    result=[]
    for n in CHANGES:
        src=PARENT/'V2'/n
        old=src.read_text() if src.is_file() else ''
        result.extend(difflib.unified_diff(old.splitlines(True),(J/n).read_text().splitlines(True),
                      fromfile='a/'+n if old else '/dev/null',tofile='b/'+n))
    return ''.join(result).encode()

def _variants():
    import chain, g5, patch
    for name,gp in zip(GENERATED,(True,False)):
        host=J/'compat7'
        src=chain.before(J/'receivers',host/'C03',host=host,with_g1=gp,g1_path=pins.D/'jobs/02/R5/G1')
        edits=g5.plan(src) if gp else patch._adapter(*(src[n+'.rs'] for n in
                      ('mod','geometry','scene','pipeline','render','v219')))
        diff=[]
        for n,body in {**edits,**{n:(J/n).read_text() for n in patch.SOURCES}}.items():
            rel=str(patch.APPLE/n)
            diff.extend(difflib.unified_diff(src.get(n,'').splitlines(True),body.splitlines(True),
                        fromfile='a/'+rel if n in src else '/dev/null',tofile='b/'+rel))
        with (J/name).open('xb') as file:
            file.write(''.join(diff).encode())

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
        parent=PARENT/'V2'/name
        if parent.is_file():
            (out/name).write_bytes(parent.read_bytes())
    patch=delta()
    assert (J/'from-r7.patch').read_bytes()==patch
    subprocess.run(['/usr/bin/patch','-p1','-F','0','-f'],input=patch,cwd=out,check=True)
    refs=[*pins.read(J/'compat.sha256'),*('cohort/'+n for n in pins.read(J/'cohort.sha256'))]
    refs.extend('owners8/'+n[11:] for n in pins.read(J/'take8.sha256'))
    for name in refs:
        dest=out/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        src=J/name if name.startswith('owners8/') else PARENT/'V2'/name
        dest.write_bytes(src.read_bytes())
    subprocess.run([sys.executable,'-B','-c','import replay; replay.pins.verify(); replay._variants()'],cwd=out,check=True)
    names=set(SAME+CHANGES+GENERATED)|set(refs)
    assert names=={str(f.relative_to(out)) for f in out.rglob('*') if f.is_file()}
    for name in names:
        assert (J/name).read_bytes()==(out/name).read_bytes(),name
    subprocess.run([sys.executable,'-B','-c','import pins; pins.verify()'],cwd=out,check=True)
    print('PASS R7 to R8 offline, byte-exact',len(names),'files, changes',len(CHANGES),'at',out)
if __name__=='__main__':
    replay()
