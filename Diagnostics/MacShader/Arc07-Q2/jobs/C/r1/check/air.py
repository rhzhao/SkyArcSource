"""Which AIR functions differ from F, and which fragment entries can reach them."""
import re,sys,hashlib,subprocess,os
from pathlib import Path
R=Path(__file__).resolve().parent.parent;sys.dont_write_bytecode=True;sys.path.insert(0,str(R));import gen
T=R/'tmp';env={**os.environ,'TMPDIR':str(T)}
def load(p,n):
    o=T/n;subprocess.run(['xcrun','-sdk','macosx','metal','-w','-fmodules-cache-path='+str(T/'modules'),'-S','-emit-llvm',str(p),'-o',str(o)],check=True,env=env)
    s=o.read_text();fn={}
    for m in re.finditer(r'^define [^@]*@([\w.$]+)\(.*?^\}',s,re.M|re.S):
        fn[m[1]]=re.sub(r'(,? ?![\w.]+ ?![0-9]+)|#[0-9]+','',m[0])
    return fn
short=lambda k:(lambda m:k[m.end():m.end()+int(m[1])] if m else k)(re.match(r'_ZL?(\d+)',k))
for lib in gen.PIN:
    f=load(gen.F/f'{lib}.metal',lib+'-F.ll')
    for tag,p in (('r1',R/f'{lib}.metal'),('hlp',R/f'hlp/{lib}.metal')):
        x=load(p,f'{lib}-{tag}.ll');d=[k for k in f if f[k]!=x.get(k)]
        def reach(k,seen):
            if k in seen:return seen
            seen.add(k)
            for c in re.findall(r'@([\w.$]+)\(',x[k]):
                if c in x:reach(c,seen)
            return seen
        hit=[k for k in x if not k.startswith('_Z') and reach(k,set())&set(d)]
        rt=lambda q:{n:sum(b.count(n) for b in q.values()) for n in ('air.intersect','air.dfdx','air.dfdy','air.fwidth','air.sample_texture','air.read_texture')}
        print(lib,tag,'added/removed',sorted(set(x)^set(f)),'changed',sorted(map(short,d)),'| reachable from',hit,'| static ops equal',rt(f)==rt(x),rt(x))
