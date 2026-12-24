"""Export only the V3 delta over the frozen, preceding transforms (R4 V1, R3 I2/I1/C03/G1 GC3)."""
import difflib
from pathlib import Path
from hashlib import sha256
import static_check as sc
import patch
import merge_probe


def delta(vb,merge=False):
    base=sc.before(vb)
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


if __name__=='__main__':
    delta(False)
    delta(True)
    delta(False,True)
