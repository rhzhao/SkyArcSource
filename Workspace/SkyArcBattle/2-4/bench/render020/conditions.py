"""Compare captured, pre-upscale Apple test frames. No FPS is derived from readback."""
import argparse,csv,hashlib
from pathlib import Path
import numpy as np
from measure import write,require

def read(path):
    pic=np.fromfile(path, dtype=np.uint8).reshape(1081,1536,4)
    return pic[:,:,2::-1].astype(np.int16)

def delta(a,b,prefix):
    e=np.abs(a-b).max(axis=2)
    return {prefix+'changed': int((e!=0).sum()),prefix+'gt8':int((e>8).sum()),prefix+'peak':int(e.max())}

def process(src,original):
    first={}
    rows=list(csv.DictReader((src/'poses.csv').open()))
    require(rows and len(rows)%12==0,'partial set')
    require(len(rows)==len(list(src.glob('*.bgra'))),'unexpected frames')
    for i,r in enumerate(rows):
        shot=r['id']
        require(int(r['frame'])==i and r['path']==f'{shot}-{i:04}.bgra' and int(r['repeat'])==i%2,'frame mismatch')
        require((int(shot)-1)//14==(0,1,2,3,2,0)[(i//2)%6],'wrong period')
        require(r['metres']==('0','16000','8000','3500')[int(r['visibility'])],'wrong visibility')
        img=src/r['path']
        a=read(img)
        key=tuple(r[x] for x in ('id','weather','visibility','fov','rt'))
        ref=first.setdefault(key,img)
        r['sha256']=hashlib.sha256(img.read_bytes()).hexdigest()
        r.update(delta(a,read(ref),'cycle_'))
        if i%2:
            r.update(delta(a,read(src/rows[i-1]['path']),'recompute_'))
        lum=a[722:]@np.array([.2126,.7152,.0722],dtype=np.float32)
        r.update(bottom_dark_pct=round(float(100*(lum<=10).mean()),3),bottom_y=round(float(lum.mean()),3))
        if original is not None:
            ref=original/r['path']
            require(ref.is_file(),'missing historical capture')
            r.update(delta(a,read(ref),'before_'))
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('src',type=Path)
    p.add_argument('--before',type=Path)
    p.add_argument('-o','--out',type=Path,required=True)
    args=p.parse_args()
    rows=process(args.src,args.before)
    write(args.out,{'check':rows})
    for metric in ('cycle_','recompute_','before_'):
        checked=[r for r in rows if metric+'peak' in r]
        if checked:
            print(metric,len(checked),'changed frames',sum(bool(r[metric+'peak']) for r in checked),
                  'peak',max(r[metric+'peak'] for r in checked))
