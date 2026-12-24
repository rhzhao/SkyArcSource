"""Export only the V3 delta over the frozen, preceding R2 transforms."""
import difflib
from pathlib import Path
from hashlib import sha256
import static_check as sc
import patch


def delta(vb):
    base=sc.before(vb)
    added,changed=patch.prepare(base.__getitem__,vb)
    assert not set(added)&set(base)
    target={**added,**changed}
    assert {**base,**target}==sc.plan(vb)
    chunks=[]
    for n,src in sorted(target.items()):
        rel='graphics/src/apple/'+n
        a=base.get(n,'')
        assert src.endswith('\n') and (not a or a.endswith('\n')), n
        chunks.extend(difflib.unified_diff(a.splitlines(True),src.splitlines(True),
                          fromfile='a/'+rel if a else '/dev/null',tofile='b/'+rel))
    out=patch.HERE/('minimal-vb.patch' if vb else 'minimal.patch')
    out.write_text(''.join(chunks))
    print(out.name,len(chunks),'lines',sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':
    delta(False)
    delta(True)
