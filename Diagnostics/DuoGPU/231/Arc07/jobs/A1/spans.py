"""Instrument ordered callback boundaries in memory only, preserving line numbers.
A marker covers the exact named subrange. Shared towers, stairs, etc. outside
are intentionally excluded. Validate output face streams against f230 after.
"""
import ast,inspect
def add_markers(reg, saved, mod, fun, markers):
    original=getattr(mod,fun)
    lines,first=inspect.getsourcelines(original)
    tree=ast.parse('\n'*(first-1)+''.join(lines))
    starts={a for a,b,g in markers}
    ends={b:g for a,b,g in markers}
    used=set()
    class Trace(ast.NodeTransformer):
        def generic_visit(self,n):
            super().generic_visit(n)
            if not isinstance(n,ast.stmt) or n.lineno not in starts|ends.keys():
                return n
            line=n.lineno
            assert line not in used
            used.add(line)
            if line in starts: src=f'__a1_start=(m.faces,m.indices//3,{line})'
            else: src=f'__a1_save(m,{ends[line]},__a1_start,{line})'
            mark=ast.increment_lineno(ast.parse(src).body[0],line-1)
            return [mark,n]
    def save(m,g,start,end):
        key=(id(m),reg.center(g))
        assert key not in saved and m.faces>start[0]
        saved[key]=(*start,m.faces,m.indices//3,end)
    tree=Trace().visit(tree)
    assert used==starts|ends.keys()
    mod.__a1_save=save
    exec(compile(tree,mod.__file__,'exec'),vars(mod))
def inject(reg,saved,port,civic,landmarks):
    def mark(mod,fun,markers): add_markers(reg,saved,mod,fun,markers)
    mark(port,'_station',[(825,914,'whole'),(927,948,'hg')])
    mark(civic,'city_hall',[(650,708,'b.g')])
    mark(civic,'castle',[(930,957,'gfoot'),(964,1021,'tg'),(1046,1100,'b.g')])
    mark(civic,'town_wall',[(1227,1241,'g_'),(1260,1308,'gfoot')])
    mark(landmarks,'works',[(1013,1025,'c.rect(0,12.2,0,6.05)')])
