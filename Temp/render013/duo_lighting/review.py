import numpy as np,os,csv
from PIL import Image
from pathlib import Path
p=Path(os.environ['TMPDIR'])
rows=list(csv.DictReader(open('flight.csv')))
def read(i): return np.asarray(Image.open(i))
for n in ['06','07','21','35','41','49']:
    files=sorted(Path('.').glob(n+'*.png')); assert len(files)==6
    r=[row for row in rows if row['id']==n];assert all(f.name==f"{n}-{int(rr['slot']):02}-{rr['variant']}-00.png" for f,rr in zip(files,r))
    ref=read(files[-1]);print(n, 'alpha',ref[:,:,3].min(),ref[:,:,3].max())
    for f in files[:-1]:
        mat=read(f)
        yz,xz=np.where(np.any(mat!=ref,axis=2))
        if yz.size:
            d=mat[yz,xz].astype(int)-ref[yz,xz].astype(int)
            m=abs(d).max(axis=1)
            print(f,yz.size,'max',m.max(),'pixels>1',(m>1).sum(),'red/gr/blue/alpha',abs(d).sum(axis=0),'bounds',xz.min(),yz.min(),xz.max(),yz.max(),'top',[(int(xz[i]),int(yz[i]),ref[yz[i],xz[i],:3].tolist(),d[i,:3].tolist()) for i in m.argsort()[::-1][:5]],flush=True)
        else: print(f,0)
