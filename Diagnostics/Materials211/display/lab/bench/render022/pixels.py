import csv,sys,numpy as np
from pathlib import Path
t=Path(sys.argv[1])
def read(p): return np.fromfile(p,np.uint8).reshape(1081,1536,4)[:,:,:3]
with (t/(sys.argv[2]+'.csv')).open('w') as f:
 w=csv.writer(f); w.writerow(['pair','id','changed','gt8','peak'])
 for folder in sys.argv[3:]:
    src=t/(sys.argv[2]+'A')/'A'
    dst=t/(sys.argv[2]+folder)/folder[0]
    a=sorted(src.glob('*.bgra'))
    assert a and [p.name for p in a]==sorted(p.name for p in dst.glob('*.bgra'))
    for p in a:
        diff=np.abs(read(p).astype(np.int16)-read(dst/p.name)).max(2)
        row=[folder,p.stem,(diff>0).sum(),(diff>8).sum(),diff.max()]
        w.writerow(row)
        if row[-1]: print(*row)
