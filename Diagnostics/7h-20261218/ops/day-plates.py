from PIL import Image
import numpy as np, csv,os,pathlib
def raw(d,k,tag):
    return np.asarray(Image.open(pathlib.Path(os.environ[d])/'phone/picsDay/data'/f'{k}-{tag}-00.png').convert('RGB'),dtype=np.int16)
def diff(a,b):
    d=np.abs(a-b).max(axis=2)
    return int(np.count_nonzero(d)),int((d>8).sum()),int(d.max())
with (pathlib.Path(os.environ['H'])/'pixel-1/day-history.csv').open('w') as f:
    w=csv.writer(f)
    w.writerow(['id','pair','changed','gt8','peak'])
    for k in '03 06 07 11 17 20 21 25'.split():
        a,d,p,q=[raw(b,k,t) for b in ('X','Y') for t in ('01-A','02-D')]
        for desc,x,y in [('189AD',a,d),('191AD',p,q),('189A_191A',a,p),('189D_191D',d,q),('delta',d-a,q-p)]:
            w.writerow([k,desc,*diff(x,y)])
        print(k,diff(a,d),diff(p,q),diff(a,p),diff(d,q))
