"""Export only the V3 delta over the frozen, preceding transforms (R5 V1, R3 I2/I1/C03/G1 GC3)."""
import difflib
from pathlib import Path
from hashlib import sha256
import static_check as sc
import patch
import merge_probe


def delta(vb,merge=False):
    base=sc.before(vb)
    variant='VB' if vb else 'VM' if merge else 'VA'
    (patch.HERE/('before-'+variant+'.sha256')).write_text(''.join(
        f'{sha256(text.encode()).hexdigest()}  {name}\n' for name,text in sorted(base.items())))
    added,changed=merge_probe.prepare(base.__getitem__) if merge else patch.prepare(base.__getitem__,vb)
    assert not set(added)&set(base)
    target={**added,**changed}
    assert {**base,**target}==sc.plan(vb,merge)
    folder=patch.HERE/'full'/('VB' if vb else 'VM' if merge else 'VA')/'graphics/src/apple'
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
    out=patch.HERE/('minimal-vb.patch' if vb else 'minimal-merge.patch' if merge else 'minimal.patch')
    out.write_text(''.join(chunks))
    print(out.name,len(chunks),'lines',sha256(out.read_bytes()).hexdigest())


def offline_delta():
    source=sc.PEER/'V3'
    chunks=[]
    for name in sorted(['patch.py','merge_probe.py','host_hooks.py','verify.py','v3.rs','v3_close.rs',
                        'tail_io.rs','v3_merge.rs','v3_vb.rs','mirror/mod.rs','mirror/audit.rs',
                        'mirror/v1.rs','mirror/indices.rs']):
        old=(source/name).read_text() if (source/name).is_file() else ''
        new=(patch.HERE/name).read_text()
        assert old.endswith('\n') or not old
        assert new.endswith('\n')
        chunks.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),
                      fromfile='a/'+name if old else '/dev/null',tofile='b/'+name))
    out=patch.HERE/'from-r4.patch'
    out.write_text(''.join(chunks))
    print(out.name,len(chunks),'lines',sha256(out.read_bytes()).hexdigest())

if __name__=='__main__':
    offline_delta()
    delta(False)
    delta(True)
    delta(False,True)
