"""Compare RGB at matched poses. Use exact PNG equality as a fast path."""
import csv,hashlib,sys
from pathlib import Path
from collections import defaultdict
from record import validate
from reduce import read,write
from PIL import Image,ImageChops
import numpy as np
def check(run):
    validate(run)
    group=defaultdict(list)
    data=run/'data'
    keys='t x y z speed mach bank yaw pitch quality fx w h out_w out_h'.split()
    for r in read(data/'flight.csv'):
        group[(r['id'],r['pose'])].append(r)
    output=[]
    for (i,k),slots in sorted(group.items()):
        assert [v['variant'] for v in slots[:2]]==['A','A']
        ref=data/f'{i}-01-A-{int(k):02}.png'
        digest=hashlib.sha256(ref.read_bytes()).hexdigest()
        img=None
        for r in slots:
            assert all(r[q]==slots[1][q] for q in keys)
            p=data/f"{i}-{int(r['slot']):02}-{r['variant']}-{int(k):02}.png"
            if p==ref:continue
            sha=hashlib.sha256(p.read_bytes()).hexdigest()
            count=gt8=peak=x=y=0
            if sha!=digest:
                if img is None: img=Image.open(ref).convert('RGB')
                diff=ImageChops.difference(img,Image.open(p).convert('RGB'))
                rect=diff.getbbox()
                if rect:
                    arr=np.asarray(diff.crop(rect)).max(axis=2)
                    count=int((arr>0).sum());gt8=int((arr>8).sum());peak=int(arr.max())
                    a,b=np.unravel_index(arr.argmax(),arr.shape)
                    x,y=rect[0]+b,rect[1]+a
            output.append(dict(id=i,t=r['t'],arm=r['variant'],sample=k,file=p.name,reference=ref.name,
                               changed=count,gt8=gt8,peak=peak,x=x,y=y,sha256=sha,baseline=digest))
    write(run/'pixels.csv',output)
    for arm in sorted({r['arm'] for r in output}):
        vv=[r for r in output if r['arm']==arm]
        print(arm,len(vv),sum(r['changed']!=0 for r in vv),sum(r['changed'] for r in vv),
              sum(r['gt8'] for r in vv),max(r['peak'] for r in vv))
if __name__=='__main__':
    for path in sys.argv[1:]:check(Path(path))
