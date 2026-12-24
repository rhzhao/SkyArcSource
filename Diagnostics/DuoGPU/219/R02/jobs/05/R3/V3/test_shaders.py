"""Known frozen Naga shape, with synthetic mutations below the top-level FS."""
import re
import patch


def check():
    patch.frozen()
    for name,counts in patch.FROZEN_CALLS.items():
        src=(patch.WORK.parent/'baseline/A1'/name).read_text()
        graph=patch.coverage_graph(src)
        assert tuple(graph.values())==counts
        attempts=0
        for fn,token in [('landscape','metal::discard_fragment();'),('hills','[[ depth(any) ]]'),
                         ('skyBase','[[ sample_mask ]]'),('place','[[clip_distance]]')]:
            match=re.search(r'(?m)^[\w:<>]+ '+fn+r'\([^;{}]*\)\s*\{',src)
            assert match,fn
            changed=src[:match.end()]+'\n    '+token+src[match.end():]
            try:patch.coverage_graph(changed)
            except ValueError as e:assert 'via '+fn in str(e),e
            else:raise AssertionError('missed '+fn)
            attempts+=1
        for a,b in [('struct facade_fsOutput {','struct facade_fsOutput { uint mask [[sample_mask]];'),
                    ('(i << 1u) & 2u','(i << 2u) & 2u')]:
            assert a in src
            try:patch.coverage_graph(src.replace(a,b))
            except ValueError:pass
            else:raise AssertionError('missed '+a)
            attempts+=1
        print(name,graph,attempts,'synthetic changes rejected')


if __name__=='__main__': check()
