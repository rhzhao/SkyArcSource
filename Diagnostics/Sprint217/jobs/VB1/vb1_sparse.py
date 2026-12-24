"""Under render030/lock.py only. Single process. Stop before 24 seconds."""
import signal, time
signal.alarm(23)
start=time.monotonic()
if time.strftime("%Y%m%d%H%M%S") >= "20261219151100": raise SystemExit("VB1 scan deadline")
import csv,sys,os
from pathlib import Path
from PIL import Image
import numpy as np
J=Path(__file__).resolve().parent
q=int(sys.argv[1])
def load(s):
    with open(J/f'q{q}-{s}.csv') as src:return list(csv.DictReader(src))
def frame(p):
    with Image.open(p) as im:
        assert im.mode=='RGBA'
        return np.frombuffer(im.tobytes(),dtype='<u4')
print('locked scan starts',time.ctime(),flush=True)
for r in load('index'):
    dst=J/f"q{q}-{r['id']}-sparse.csv"
    if dst.exists():continue
    if time.monotonic()-start>18:break
    a=frame(r['A'])
    b=frame(r['B'])
    k=np.flatnonzero(a!=b)
    w=int(r['width'])
    assert len(k)==int(r['AB_n'])
    def get(c):
        return [int((c>>(8*t))&255) for t in range(4)]
    out=[]
    for p in k:
        ac=get(int(a[p]))
        bc=get(int(b[p]))
        assert ac[3]==bc[3]
        n=max(abs(x-y) for x,y in zip(ac,bc))
        out.append((r['id'],int(p)%w,int(p)//w,n,*ac[:3],*bc[:3]))
    assert max((z[3] for z in out),default=0)==int(r['AB_peak'])
    del a,b,k
    with open(dst.with_suffix('.tmp'),'w') as f:
        cw=csv.writer(f)
        cw.writerow(['id','x','y','peak','Ar','Ag','Ab','Br','Bg','Bb'])
        cw.writerows(out)
    dst.with_suffix('.tmp').rename(dst)
    if int(r['id'])%14==0:print(r['id'], round(time.monotonic()-start,2),flush=True)
print('locked scan ends',time.ctime(),round(time.monotonic()-start,2),flush=True)
