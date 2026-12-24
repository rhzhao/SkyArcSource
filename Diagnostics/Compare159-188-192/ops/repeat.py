"""Re-test scene cold starts and build-to-build differences at identical pixel coordinates."""
from pathlib import Path
import csv,os,collections,sys,hashlib,numpy as np
from PIL import Image
import image_stats as imst
D=imst.root;B=imst.out.parent
def rgb(p):
 with Image.open(p) as f:return np.asarray(f)[:,:,:3]
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def run():
 repeats=[];cold=[];sources=[]
 def path(v,m,n='run1'):return D/'raw'/str(v)/m/n/'photos/data'
 def compare(v,m,lab):
    first=path(v,m,lab)
    raw=read(first/'flight.csv')
    for row in raw:
        name=row['id']+'.png'
        if lab!='repeat':continue
        dest=B/'repeats'/str(v)/m
        dest.mkdir(parents=True,exist_ok=True)
        img=first/name
        assert not (dest/name).exists() or (dest/name).samefile(img)
        if not (dest/name).exists():os.link(img,dest/name)
        sources.append(dict(id=row['id'],build=v,mode=m,image=str((dest/name).relative_to(B)),sha256=hashlib.sha256(img.read_bytes()).hexdigest()))
    for r in read(first/'warmup/flight.csv'):
        mfile=first/'warmup'/(r['id']+'.png')
        dest=B/'warmup'/str(v)/m/lab
        dest.mkdir(parents=True,exist_ok=True)
        if not (dest/mfile.name).exists():os.link(mfile,dest/mfile.name)
        cold.append(dict(id=r['id'],build=v,mode=m,run=lab,image=str((dest/mfile.name).relative_to(B)),**imst.measure(rgb(mfile),rgb(first/mfile.name))))
 for m in ('native','balanced'):
    for v in (188,159,192):
        for lab in ['run1','repeat']+(['full'] if v==159 and m=='native' else []):
            if (path(v,m,lab).parent/'valid.json').exists():compare(v,m,lab)
    a,b=path(188,m),path(192,m)
    p,q=path(188,m,'repeat'),path(192,m,'repeat')
    if not ((p.parent/'valid.json').exists() and (q.parent/'valid.json').exists()):continue
    def pose(folder):
        return [[row[k] for k in ('id','t','x','y','z','bank','yaw','pitch','speed','mach','streaming','quality','rt','fx','w','h','out_w','out_h')] for row in read(folder/'flight.csv')]
    assert pose(a)==pose(b)==pose(p)==pose(q)
    for n in range(1,57):
        idx=f'{n:02d}';f=idx+'.png'
        x,y,x1,y1=[rgb(folder/f) for folder in [a,b,p,q]]
        def delta(s,t):return np.max(np.abs(np.subtract(s,t,dtype=np.int16)),axis=2)
        d,e,dx,dy=delta(x,y),delta(x1,y1),delta(x,x1),delta(y,y1)
        def count(v):return int(np.count_nonzero(v))
        def row(name,img):
            return {name+'_changed':count(img),name+'_gt8':count(img>8),name+'_gt32':count(img>32),name+'_peak':int(img.max())}
        yy,xx=np.unravel_index(np.argmax(d),d.shape)
        repeats.append(dict(id=idx,mode=m,**row('first',d),**row('second',e),**row('self188',dx),**row('self192',dy),both_gt8=count((d>8)&(e>8)),stable_gt8=count((d>8)&(e>8)&(dx<=2)&(dy<=2)),stable_gt32=count((d>32)&(e>32)&(dx<=2)&(dy<=2)),first_peak_x=xx,first_peak_y=yy,second_at_peak=e[yy,xx],self188_at_peak=dx[yy,xx],self192_at_peak=dy[yy,xx]))
 if sources:imst.write('repeats-index',sorted(sources,key=lambda r:(r['id'],r['mode']=='balanced',(188,159,192).index(r['build']))))
 if cold:imst.write('cold',sorted(cold,key=lambda r:(r['id'],r['mode']=='balanced',(188,159,192).index(r['build']),r['run'])))
 if repeats:imst.write('repeat',sorted(repeats,key=lambda r:(r['id'],r['mode']=='balanced')))
 print('self comparisons',len(repeats),'raw repeats',len(sources),'warmup images',len(cold))
if __name__=='__main__':run()
