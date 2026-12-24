import sys; sys.path.insert(0,'.')
import airdiff as A, difflib
from collections import defaultdict
for lib in sys.argv[1:]:
    f=A.functions(open(f'../constants/air/{lib}-F.ll').read()); g=A.functions(open(f'../constants/air/{lib}-DUMMY.ll').read())
    d=defaultdict(list)
    for k in f: d[A.verdict(f[k],g[k])].append(k)
    print(lib,{k:len(v) for k,v in d.items()})
    for k in d['other']:
        x,y=A.OPS(f[k]),A.OPS(g[k]); c1,c2=A.CALLS(f[k]),A.CALLS(g[k])
        print(' ',k[:26].ljust(26),{q:(x[q],y[q]) for q in x|y if x[q]!=y[q]},'calls',[(q[:22],c1[q],c2[q]) for q in c1|c2 if c1[q]!=c2[q] and 'llvm' not in q])
