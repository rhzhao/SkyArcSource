import importlib.util, random, sys
spec=importlib.util.spec_from_file_location('pulse',sys.argv[1]); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
b=open(sys.argv[2]).read(); o=m.apply(b)
old,M,F=m._load(b,False); new,_,_=m._load(o,False)
rng=random.Random(5); from collections import Counter
c=Counter()
for _ in range(15000):
    g,p=m._globals(rng,F),m._point(rng,F)
    _,log=new(p,g,0.0)
    if not log: continue
    flags,keep=log[0]
    mx=max(old(p,g,v)[0] for v in m.SWEEP)
    shock=g.pulse.x+g.pulse.y>0.005
    key=('shock' if shock else 'wing', 'gated' if not any(flags) else ('quiet' if keep==0 else 'run'), 'dead' if mx<=0.003 else 'live')
    c[key]+=1
for k in sorted(c): print(k,c[k])
