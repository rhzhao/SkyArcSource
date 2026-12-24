"""Paired motion images with the *same* D baseline and pose; no reordering."""
from pathlib import Path
import sys
import csv
from PIL import Image
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from measure import write,require

def load(d,arms):
    rows={}
    with (d/'flight.csv').open() as f:
        for r in csv.DictReader(f):
            if r['variant'] not in arms:continue
            key=(r['id'],r['pose'],r['variant'])
            require(key not in rows and r['status']=='4' and r['interrupted']=='0','ambiguous pose')
            rows[key]=r
    return rows

def photo(d,r,i):
    name=f"{r['id']}-{i:02}-{r['variant']}-{int(r['pose']):02}.png"
    p=d/name
    with Image.open(p) as im:
        pic=np.asarray(im.convert('RGB'),dtype=np.int16)
        require(im.size==(int(r['out_w']),int(r['out_h'])), 'size')
    return p,pic

def compare(d,e,arm,out):
    items=load(d,'D')
    new=load(e,arm)
    require(len(new)==len(items) and items,'frame mismatch')
    rows=[]
    for (shot,pose,_),a in items.items():
        x=new[shot,pose,arm]
        for k in ('id','t','period','x','y','z','speed','mach','bank','yaw','pitch','quality','rt','fx','w','h','out_w','out_h'):
            require(a[k]==x[k],(shot,pose,k))
        one,A=photo(d,a,2)
        two,X=photo(e,x,2 if arm=='D' else 3)
        diff=np.abs(A-X).max(axis=2)
        rows.append(dict(id=shot,pose=pose,t=a['t'],heat1=a['thermal'],heat2=x['thermal'],first=str(one),second=str(two),
                         changed=int(np.count_nonzero(diff)),gt8=int((diff>8).sum()),peak=int(diff.max())))
    write(out,{'pair':rows})
    print(out.name,len(rows),sum(r['changed'] for r in rows),sum(r['gt8'] for r in rows),max(r['peak'] for r in rows))
if __name__=='__main__':compare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
