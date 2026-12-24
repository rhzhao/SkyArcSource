from collect import *
from statistics import median
from PIL import Image
import numpy as np
def data(name):
    root=P/'runs'/slug(name)
    hashes=load(root/'record.json')['hashes']
    for p,h in hashes.items():require(sha(root/p)==h,'modified '+p)
    evidence=check(root)
    path=root/'data'
    return evidence,rows(path/'flight.csv'),rows(path/'nora.csv'),path
def fixed(name):
    m,f,n,path=data(name)
    require(m['mode']=='nora-photos','fixed mode')
    keys=[('town',7.37,9.6),('dome',8.60,9.60),('east',16.30,17.30),('route',0,21)]
    v={}
    for k,l,h in keys:
        g=[(float(x['gpu_end_s'])-float(x['gpu_start_s']))*1000 for x,y in zip(f,n) if l<=float(x['t'])<h and y['shot']=='0']
        v[k]=round(median(g),5)
        v[k+'N']=len(g)
    return m,f,n,path,v
def compare(a,b):
    x,f,n,p,u=fixed(a);y,g,o,q,v=fixed(b)
    require(x['period']==y['period'] and x['build']==y['build'],'period/build')
    for left,right,keys in [(f,g,'id period scene t x y z speed mach bank yaw pitch streaming weather'),(n,o,'serial id t cx cy cz agl gear aircraft throttle planar shot')]:
        for i,(r,s) in enumerate(zip(left,right)):
            for k in keys.split():require(r[k]==s[k],f'frame {i} {k}')
    cuts=lambda name:[s for s in (P/'runs'/name/'launch.log').read_text().splitlines() if s.startswith('S07Tiles shot=')]
    require(len(cuts(a))==5 and cuts(a)==cuts(b) and all('settled=true pending=false' in t for t in cuts(a)),'tile set')
    out=[]
    for j in range(1,6):
        name=f'Nora-{j:02}.png'
        r,s=p/name,q/name
        count=0
        if sha(r)!=sha(s):
            A=np.array(Image.open(r).convert('RGBA'));B=np.array(Image.open(s).convert('RGBA'))
            count=int((A!=B).any(axis=-1).sum())
        out.append([name,sha(r),sha(s),count])
    ok=all(x[k]==y[k] for k in ('connection','battery','heat')) and len(x['heat'])==len(x['battery'])==1
    result=dict(a=a,b=b,left=u,right=v,comparability=ok,shots=out)
    dest=P/'results'/(a+'_'+b+'.json')
    if dest.exists():require(load(dest)==result,'changed comparison')
    else:put(dest,result)
    print(a,b,u,v,ok,[o[-1] for o in out])
    require(not any(row[-1] for row in out),'different images')
if __name__=='__main__':compare(*sys.argv[1:])
