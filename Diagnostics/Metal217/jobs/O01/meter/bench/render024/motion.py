"""Matched poses in stable file order. No interpolated frames."""
import csv, sys
from pathlib import Path
import numpy as np
from PIL import Image

def read(p):
    assert p.stat().st_size==1081*1536*4
    return np.memmap(p,np.uint8,mode='r').reshape(1081,1536,4)[:,:,2::-1]

def main(a,b,dst):
    files=sorted(a.glob('*.bgra'))
    assert len(files)==96 and [f.name for f in files]==sorted(p.name for p in b.glob('*.bgra'))
    dst.mkdir(exist_ok=False)
    with (dst/'motion.csv').open('w') as f:
        w=csv.writer(f)
        w.writerow(['id','ms','changed','gt8','peak','x','y'])
        for shot in ('16','17','19','20','21','27'):
            frames=[p for p in files if p.name.startswith(shot+'-')]
            assert len(frames)==16
            peak=gt=diff=0
            for i,p in enumerate(frames):
                x,y=read(p),read(b/p.name)
                q=np.abs(x.astype('int16')-y).max(2)
                j,k=np.unravel_index(q.argmax(),q.shape)
                w.writerow([*p.stem.split('-'),(q>0).sum(),(q>8).sum(),q.max(),k,j])
                peak=max(peak,q.max())
                gt+=(q>8).sum()
                diff+=(q>0).sum()
                if i==8 or q.max()>8:
                    for label,img in [('base',x),('dusk',y)]:
                        Image.fromarray(img).save(dst/(p.stem+'-'+label+'.png'))
            print(shot,'peak',peak,'>8',gt,'changed',diff)
if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
