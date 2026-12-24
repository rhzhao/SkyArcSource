"""Per-pose night audit. The RGB>8 count flags frames for inspection.
A relative comparison against a simultaneous control determines attribution.
"""
from pathlib import Path
import sys,csv,collections
import numpy as np
from conditions import read,delta
from measure import require,write

def group(folder):
    with (folder/'pairs.csv').open() as f:
        rows=list(csv.DictReader(f))
    require(len(rows)==406 and len({r['file'] for r in rows})==406,'missing/duplicate capture')
    require(set(x.name for x in folder.glob('*.bgra'))=={r['file'] for r in rows},'missing/extra file')
    groups=collections.defaultdict(list)
    for i,row in enumerate(rows):
        require(row['file']==f"{row['id']}-{i:04}.bgra",'frame order')
        groups[int(row['id']),int(row['pose'])].append(row)
    for shot in range(43,57):
        for pose,state in enumerate(((0,0),(1,0),(2,0),(0,1),(0,2),(0,3),(0,0))):
            items=groups[shot,pose]
            require([int(r['slot']) for r in items]==list(range(-int(pose==0),4)), 'missing slots')
            require(''.join(r['arm'] for r in items[-4:])==('ANNA' if (shot-43+pose)%2==0 else 'NAAN'),'order')
            require(all((int(r['weather']),int(r['visibility']))==state for r in items),'wrong weather')
            if pose==0:require(items[0]['arm']==items[1]['arm'],'warmup mismatch')
    return groups

def compare(folder,out=None):
    g=group(folder)
    results=[]
    for shot in range(43,57):
        for pose in range(7):
            rows=g[shot,pose]
            a,b=[[r for r in rows[-4:] if r['arm']==k] for k in 'AN']
            pairs=[('AA',*a),('NN',*b),('AN',a[0],b[0]),('AN2',a[1],b[1])]
            if pose==0:pairs.append(('warmup-'+rows[0]['arm'],rows[0],rows[1]))
            if pose==6:
                for arm in 'AN':
                    starts=[r for r in g[shot,0][-4:] if r['arm']==arm]
                    ends=[r for r in rows[-4:] if r['arm']==arm]
                    for i,(x,y) in enumerate(zip(starts,ends)):pairs.append((f'return-{arm}{i}',x,y))
            for name,x,y in pairs:
                stats=delta(read(folder/x['file']),read(folder/y['file']),'')
                results.append(dict(id=shot,pose=pose,weather=x['weather'],visibility=x['visibility'],
                              name=name,x=x['file'],y=y['file'],**stats))
    summary=[]
    for name in dict.fromkeys(p['name'] for p in results):
        r=[p for p in results if p['name']==name]
        summary.append(dict(name=name,n=len(r),frames=sum(p['changed']>0 for p in r),
            changed=sum(p['changed'] for p in r),gt8=sum(p['gt8'] for p in r),
            peak=max(p['peak'] for p in r),file=max(r,key=lambda p:p['peak'])['x']))
        print(*summary[-1].values())
    write(out or folder/'review',{'comparison':results,'summary':summary})
    require(all(r['gt8']==0 for r in results),'RGB > 8, inspect the source pairs before acceptance')

def repeat(one,two,out):
    g,h=group(one),group(two)
    results=[]
    for k,items in g.items():
        for a,b in zip(items,h[k]):
            require(a==b,'cross-run key mismatch')
            x,y=read(one/a['file']),read(two/b['file'])
            if np.array_equal(x,y):continue
            diff=y-x
            row,col=np.unravel_index(np.abs(diff).max(axis=2).argmax(),x.shape[:2])
            rgb=lambda arr:' '.join(map(str,arr[row,col]))
            results.append(dict(**a,**delta(x,y,''),x=col,y=row,first=rgb(x),second=rgb(y)))
    write(out,{'cross-run':results})
    print('cross-process changes',len(results),'over 8',sum(r['gt8'] for r in results))
    for r in results:
        if r['gt8']:print(r['file'],r['arm'],r['x'],r['y'],r['first'],r['second'])

if __name__=='__main__':
    if len(sys.argv)==4:repeat(*map(Path,sys.argv[1:]))
    else:compare(*map(Path,sys.argv[1:]))
