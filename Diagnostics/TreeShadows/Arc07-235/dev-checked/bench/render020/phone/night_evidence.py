"""Inspect the weather-dependent pair of dock samples, preserving the source images."""
import sys,csv
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from measure import require,write
from conditions import read,delta

def verify(p):
    logs=[]
    for n in range(3):
        path=p/f'test{n}-review/check.csv'
        with path.open() as f:rows=list(csv.DictReader(f))
        require(len(rows)==504 and all(r['rt']=='true' for r in rows),'captures')
        logs.append(rows)
    stats=[]
    for a,b in [(0,1),(1,2),(0,2)]:
        for k,l in zip(logs[a],logs[b]):
            require(all(k[key]==l[key] for key in ('id','pose','frame','weather','visibility','metres','path','fov','repeat')), 'wrong view')
            if int(k['id'])<=42:continue
            if k['sha256']==l['sha256']:diff=dict(changed=0,gt8=0,peak=0)
            else:diff=delta(read(p/f'test{a}'/k['path']),read(p/f'test{b}'/l['path']),'')
            stats.append(dict(route=k['id'],pair=f'{a}-{b}',file=k['path'],**diff))
        group=[r for r in stats if r['pair']==f'{a}-{b}']
        print(a,b,len(group),sum(r['gt8'] for r in group),max(r['peak'] for r in group))

    pixels=[]
    for rep in range(1,7):
        d=p/f'dock{rep}'
        for weather in range(3):
            def sample(i):
                name=f'49-{weather*10+i:04}.bgra'
                path=d/name
                return np.memmap(path,mode='r',dtype='u1',shape=(1081,1536,4))[:,:,2::-1]
            def mirror(i):
                path=d/'mirror'/f'49-{weather*10+i:04}.bgra'
                return np.memmap(path,mode='r',dtype='u1',shape=(541,768,4))[:,:,2::-1]
            for x,y in [(1349,942),(1348,949)]:
                def rgb(i):return ' '.join(map(str,sample(i)[y,x]))
                pixels.append(dict(rep=rep,weather=weather,x=x,y=y,base=rgb(1),full=rgb(2),
                    no_mirror=rgb(3),sampled=rgb(4),sampled_full=rgb(5),uv_fraction=rgb(6),uv=rgb(7),
                    repeat_full=rgb(8),repeat=rgb(9),
                    full_map_diff=np.count_nonzero((mirror(1)!=mirror(2)).any(axis=2))))
    write(p/'review',{'levels':stats,'dock':pixels})
    for state,x in [(1,1349),(2,1348)]:
        print(state,[(r['base'],r['full'],r['no_mirror'],r['sampled'],r['uv_fraction']) for r in pixels if r['weather']==state and r['x']==x])
if __name__=='__main__':verify(Path(sys.argv[1]))
