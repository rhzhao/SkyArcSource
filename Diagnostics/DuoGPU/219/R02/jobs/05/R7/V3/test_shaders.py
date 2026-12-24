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


def derivative_paths():
    from collections import deque
    for file in patch.FROZEN_CALLS:
        source=(patch.WORK.parent/'baseline/A1'/file).read_text()
        heads=re.finditer(r'(?m)^(?:(?:fragment|vertex|inline|static)\s+)*[\w:<>]+\s+(\w+)\s*\([^;{}]*\)\s*\{',source)
        functions={m[1]:(m.start(),source[m.start():source.index('\n}',m.end())]) for m in heads}
        assert '127)' in functions['facade_vs'][1] and '3.5' in functions['unpack_survey'][1]
        assert 'g.origin' in functions['place'][1] and 'g.vp' in functions['place'][1]
        queue=deque([['facade_fs']])
        found={}
        visited=set()
        while queue:
            path=queue.popleft()
            if path[-1] in visited:continue
            visited.add(path[-1])
            at,body=functions[path[-1]]
            for op in re.finditer(r'metal::(fwidth|dfdx|dfdy)\(([^)]+)\)',body):
                line=source.count('\n',0,at+op.start())+1
                found.setdefault(op[1],[]).append((' -> '.join(path),line,op[2]))
            for child in re.findall(r'\b(\w+)\s*\(',body):
                if child in functions:queue.append(path+[child])
        print(file,'facade_vs -> unpack_survey -> place, tag 127 maps to 3.5')
        for kind,paths in found.items():
            for path,line,arg in paths:
                print(file,line,path,kind,arg)
        assert any('landscape' in p and '.local' in arg for p,line,arg in found['fwidth'])
        assert 'discard_fragment' in functions['facade_clip_fs'][1]
        assert 'discard_fragment' not in functions['facade_fs'][1]


if __name__=='__main__':derivative_paths()
