"""Re-apply the review deltas in memory. No checkout writes."""
from pathlib import Path
import importlib.util
import re
import patch

here=Path(__file__).resolve().parent


def replay(before,delta,allowed=None):
    result=dict(before)
    src=delta.splitlines(keepends=True)
    n=0
    while n<len(src):
        assert src[n].startswith('--- ') and src[n+1].startswith('+++ b/')
        rel=Path(src[n+1][6:].strip())
        assert rel in (allowed if allowed is not None else (patch.GEOM,patch.SCENE,patch.CORE,patch.CUTTER,patch.RENDER,patch.APPLE/"mod.rs"))
        assert (src[n].strip()=='--- /dev/null')==(rel not in result)
        lines=before.get(rel,'').splitlines(keepends=True)
        dst=[]
        old=0
        n+=2
        while n<len(src) and src[n].startswith('@@ '):
            h=re.fullmatch(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n',src[n])
            a,count,b,added=map(lambda v:int(v or 1),h.groups())
            first=max(0,a-1)
            assert old<=first
            dst.extend(lines[old:first])
            old=first
            size=len(dst)
            assert len(dst)==b-1
            n+=1
            while n<len(src) and not src[n].startswith(('@@ ','--- ')):
                c,s=src[n][0],src[n][1:]
                assert c in ' +-'
                if c!='+':
                    assert lines[old]==s
                    old+=1
                if c!='-':
                    dst.append(s)
                n+=1
            assert old-first==count and len(dst)-size==added
        dst.extend(lines[old:])
        result[rel]=''.join(dst)
    return result


if __name__=='__main__':
    root=patch.D/'baseline/src218'
    spec=importlib.util.spec_from_file_location('r3',patch.D/'jobs/05/R3/V1/patch.py')
    prior=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prior)
    current=patch.plan(root)
    for name,source in [('minimal.patch',{r:(root/r).read_text() for r in (patch.GEOM,patch.SCENE,patch.RENDER)}),
                        ('from-r3.patch',prior.plan(root))]:
        assert replay(source,(here/name).read_text())==current
        print(name,'matches all five generated sources')
    edge=dict(current)
    edge[patch.CORE]=patch._edges(edge[patch.CORE])
    assert replay(current,(here/'edge-only.patch').read_text())==edge
    print('future edge control isolated. Default executable path remains disabled')
    for rel,s in current.items():
        assert (here/'full'/rel).read_text()==s
    mod=patch.APPLE/'mod.rs'
    assert replay({mod:(root/mod).read_text()},(here/'standalone-close.patch').read_text())=={mod:patch.finish_hook((root/mod).read_text())}
    assert (here/'standalone'/mod).read_text()==patch.finish_hook((root/mod).read_text())
    print('full snapshot and optional no-V3 finalization hook identical')
    isolated={Path('mirror')/n:(here/'mirror'/n).read_text() for n in ('mirror_parent.rs','c04mirror219.rs')}
    assert replay({},(here/'mirror-independent.patch').read_text(),isolated.keys())==isolated
    assert 'mirror_parent' not in (here/'minimal.patch').read_text()
    print('mirror-independent.patch adds two unconnected files, main patch has no mirror hook')
