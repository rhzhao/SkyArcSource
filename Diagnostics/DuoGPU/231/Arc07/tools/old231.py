import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import analysis231 as a
from analysis231 import *
old=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
sw.check();k=0;bad=0;kept=0;t=0;nv=0
for d in sorted((old/'runs').glob('*/data')):
    m=load(d/'nora219.json')
    if m['mode']!='nora': continue
    f=rows(d/'flight.csv');n=rows(d/'nora.csv')
    fs=build(f,n)
    for cut in sw.CUTS:
        w=sw.window(fs,cut)
        alt=score.display([dict(serial=i,t=t,show=p)for i,t,p,*other in fs if t>=cut*MS])
        require(all(alt[a]==w[a] for a in ('frames','fps','worst')) and all(abs(alt[key]-w[key])<.000011 for key in ('p95_ms','p99_ms','longest_ms')) and alt['first']==w['first_min_serial'],'clock')
        k+=1
    for i,key,value in [(len(f)-1,'present_seen','0'),(len(f)-1,'displayed','0'),(len(f)-1,'aircraft','Arc49'),(len(f)-1,'shot','1'),(len(f)-1,'serial','1')]:
        q=n.copy();q[i]=dict(q[i],**{key:value})
        try: build(f,q)
        except RuntimeError: nv+=1; continue
        raise AssertionError('missed '+key)
    tag=old/'results'/(d.parent.name+'.json')
    if tag.is_file():
        x=load(tag)
        for c in x['cuts']:
            w=sw.window(fs,c['cut_ms'])
            require(all(w[a]==c[a] for a in ('frames','fps','worst','p95_ms','p99_ms','longest_ms')),'historical')
            kept+=1
    t+=len(fs)
print('old frames',t,'dual clock',k,'original compare',kept,'negative',nv)
a=[dict(t=t*MS,gpu=t) for t in (7369,7370,7399,7400,7469,7470,9569,9570,9599,9600)]
g=split(a,7370*MS,9600*MS);assert len(g)==23 and g[0][2]==4 and g[-1][2]==2 and sum(x[2] for x in g)==8
h=split(a,7370*MS,9600*MS,True);assert len(h)==23 and h[0][2]==2 and h[-1][2]==3
print('partial edge OK')
