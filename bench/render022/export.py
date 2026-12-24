from PIL import Image
import numpy as np,sys,csv
from pathlib import Path
d,t=map(Path,sys.argv[1:])
with (t/'final.csv').open('w') as f:
 w=csv.writer(f); w.writerow(['id','darker8','brighter8','gt8','peak'])
 for p in sorted((t/'final').glob('*.bgra')):
    arrays=[]
    for path in [d/'final'/p.name,p]:
        b=path.read_bytes()
        arrays.append(np.frombuffer(b,np.uint8).reshape(1081,1536,4)[:,:,:3])
        if path==p: Image.frombytes('RGB',(1536,1081),b,'raw','BGRX').save(p.with_suffix('.png'))
    delta=arrays[1].astype(np.int16)-arrays[0]
    m=delta.mean(2)
    row=[p.stem,(m< -8).sum(),(m>8).sum(),(abs(delta).max(2)>8).sum(),abs(delta).max()]
    print(*row); w.writerow(row)
