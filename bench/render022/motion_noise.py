import numpy as np,sys,csv
from pathlib import Path
t=Path(sys.argv[1])
def read(k,p):
 return np.memmap(t/('check'+k)/k[0]/p,np.uint8,mode='r').reshape(1081,1536,4)[:,:,:3]
files=sorted((t/'checkA/A').glob('*.bgra'))
assert len(files)==96
with (t/'cross.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['frame','AA','BB','AB','outside_both8','peak_outside'])
 for path in files:
    a,b,c,d=[read(k,path.name).astype(np.int16) for k in ['A','A2','B','B2']]
    aa,bb,ab=[np.abs(x-y).max(2) for x,y in [(a,b),(c,d),(a,c)]]
    clean=np.where((aa==0)&(bb==0),ab,0)
    w.writerow([path.stem,aa.max(),bb.max(),ab.max(),(clean>8).sum(),clean.max()])
