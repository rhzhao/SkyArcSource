"""Export only the V3 delta over the frozen, preceding transforms (R7 V1, frozen R6 I2/I1, C03 R5 or R7, G1 R3 GC3)."""
import difflib
from pathlib import Path
from hashlib import sha256
import static_check as sc
import patch
import merge_probe


def delta(vb,merge=False,*,r7=False):
    base=sc.r7_base(vb) if r7 else sc.before(vb)
    dest=patch.HERE/'c03-r7' if r7 else patch.HERE
    dest.mkdir(exist_ok=True)
    variant='VB' if vb else 'VM' if merge else 'VA'
    (dest/('before-'+variant+'.sha256')).write_text(''.join(
        f'{sha256(text.encode()).hexdigest()}  {name}\n' for name,text in sorted(base.items())))
    added,changed=merge_probe.prepare(base.__getitem__) if merge else patch.prepare(base.__getitem__,vb)
    assert not set(added)&set(base)
    target={**added,**changed}
    assert {**base,**target}==sc.plan(vb,merge,r7=r7)
    folder=dest/'full'/('VB' if vb else 'VM' if merge else 'VA')/'graphics/src/apple'
    folder.mkdir(parents=True,exist_ok=True)
    for n,text in target.items():
        (folder/n).write_text(text)
    assert {f.name:f.read_text() for f in folder.iterdir()}==target
    chunks=[]
    for n,src in sorted(target.items()):
        rel='graphics/src/apple/'+n
        a=base.get(n,'')
        assert src.endswith('\n') and (not a or a.endswith('\n')), n
        chunks.extend(difflib.unified_diff(a.splitlines(True),src.splitlines(True),
                          fromfile='a/'+rel if a else '/dev/null',tofile='b/'+rel))
    out=dest/('minimal-vb.patch' if vb else 'minimal-merge.patch' if merge else 'minimal.patch')
    out.write_text(''.join(chunks))
    print(out.relative_to(patch.HERE),len(chunks),'lines',sha256(out.read_bytes()).hexdigest())


def offline_delta():
    source=sc.PEER/'V3'
    chunks=[]
    for name in sorted({str(p.relative_to(patch.HERE)) for pattern in
                        ('*.py','*.rs','*.sh','*.metal','mirror/*.rs') for p in patch.HERE.glob(pattern)}):
        old=(source/name).read_text() if (source/name).is_file() else ''
        new=(patch.HERE/name).read_text()
        assert old.endswith('\n') or not old
        assert new.endswith('\n')
        chunks.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                      fromfile='a/'+name if old else '/dev/null',tofile='b/'+name))
    out=patch.HERE/'from-r7.patch'
    out.write_text(''.join(chunks))
    print(out.relative_to(patch.HERE),len(chunks),'lines',sha256(out.read_bytes()).hexdigest())

def collector_sources(*,c03):
    # Return text only. No recorder code is executed or installed.
    import host_hooks as hh
    i2=sc.module(sc.OPS7/'I2')
    files=(i2.NORA,i2.FLIGHT)
    before={n:i2.transform(n,(sc.D/'baseline/src218'/n).read_text()) for n in files}
    nora,flight=hh.forward(*(before[n] for n in files))
    return before,{i2.NORA:nora,i2.FLIGHT:hh.after_flush(flight,c03=c03)}


def collector_patch(*,c03):
    before,after=collector_sources(c03=c03)
    chunks=[]
    for n in sorted(after):
        chunks.extend(difflib.unified_diff(before[n].splitlines(True),after[n].splitlines(True),
                                          fromfile='a/'+n,tofile='b/'+n))
        print(n,'before',sha256(before[n].encode()).hexdigest(),'after',sha256(after[n].encode()).hexdigest())
    out=(patch.HERE if c03==5 else patch.HERE/'c03-r7')/'collector.patch'
    out.write_text(''.join(chunks))
    print(out.relative_to(patch.HERE),len(chunks),'lines',sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':
    offline_delta()
    for r7 in (False,True):
        delta(False,r7=r7)
        delta(True,r7=r7)
        delta(False,True,r7=r7)
        collector_patch(c03=6 if r7 else 5)
