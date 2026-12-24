from pathlib import Path
import os
import numpy as np
from PIL import Image
from repeat import rgb,read
import image_stats as imst
D=imst.root;B=imst.out.parent
system=[]
for v in (188,159,192):
 for mode in ('native','balanced'):
    for label in ('run1','repeat'):
        p=D/'raw'/str(v)/mode/label/'photos'
        if not (p/'valid.json').exists():break
        obs=read(p/'data/flight.csv')
        assert len(obs)==56 and all(int(x['streaming'])==0 for x in obs)
        meta=[[r[k] for k in ('id','t','x','y','z','bank','yaw','pitch','speed','mach','streaming','quality','rt','fx','w','h','out_w','out_h')] for r in obs]
        if label=='run1':anchor=meta;continue
        assert meta==anchor
        for j in range(56):
            idx=f'{j+1:02d}'
            f=idx+'.png'
            a=rgb(p.parent.parent/'run1/photos/data'/f)
            b=rgb(p/'data'/f)
            system.append(dict(id=idx,build=v,mode=mode,slot=1+j//14,**imst.measure(a,b)))
if system:imst.write('self',sorted(system,key=lambda r:(r['id'],r['mode']=='balanced',(188,159,192).index(r['build']))))
print(len(system),'self checks')
