import numpy as np,sys,csv
from pathlib import Path
from PIL import Image
def img(f):return np.fromfile(f,np.uint8).reshape(1081,1536,4)[:,:,:3][:,:,::-1]
a,b=sys.argv[1:]
with open(f'{a}-{b}.csv','w') as f:
 w=csv.writer(f);w.writerow(['id','changed8','darker8','brighter8','peak','gpuA','gpuB'])
 for file in sorted(Path(a).glob('*.bgra')):
    tag=file.name[:2];src=img(file);dst=img(Path(b)/file.name)
    d=dst.astype(int)-src;delta=d.mean(axis=-1)
    row=[tag,(abs(d).max(-1)>8).sum(),(delta< -8).sum(),(delta>8).sum(),abs(d).max()]+[next(r['gpu_ms'] for r in csv.DictReader(open(q+'/profile.csv')) if r['id']==tag) for q in (a,b)]
    w.writerow(row);print(*row)
    if tag in ['06','20','21','35','49']:
     pair=np.vstack([src,dst]);Image.fromarray(pair).resize((768,1081)).save(f'{a}-{b}-{tag}.png')
