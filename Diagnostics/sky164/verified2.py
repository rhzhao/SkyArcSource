from PIL import Image
import numpy as np, csv
from pathlib import Path
P=Path('/tmp/sky164')
R=Path('reports/apple164')
A=Path('reports/apple163/frames')
def image(base, name):return np.asarray(Image.open(base/name).convert('RGBA')).astype('int16')
with open(R/'quality.csv','w',newline='') as f:
 out=csv.writer(f)
 out.writerow(['profile','id','changed_pixels','max_channel_delta','match_163_repeat_value_at_same_pixel','outside_repeat_variation','worst_outside_163_range','mean_absolute_delta_rgb'])
 for mode,before,candidate,old in [('rt','163','deliver-rt',['first-163','repeat0','base-check1','base-check2','extra163-1','extra163-2']),('mobile','mobile','deliver-mobile',['budget-163-1','budget-163-2','budget-163-3','mob48-1','mob48-2']),('raster','raster','deliver-raster',['old-raster','raster163-3','raster163-4']),('eco','eco','deliver-eco',[])]:
  total=changed=common=0
  for pic in sorted((P/candidate).glob('*.png')):
   base=image(A/before,pic.name)
   final=image(pic.parent,pic.name)
   changed_mask=(base!=final).any(axis=2)
   n=int(changed_mask.sum())
   total+=base.shape[0]*base.shape[1]
   changed+=n
   found=extra=peak=''
   if n and old:
    repeats=[image(P/r,pic.name)[changed_mask] for r in old if (P/r/pic.name).is_file()]
    if repeats:
     refs=np.stack([base[changed_mask],*repeats])
     this=final[changed_mask]
     found=int((refs==this).all(axis=2).any(axis=0).sum())
     common+=found
     diff=np.maximum(0,np.maximum(this-refs.max(axis=0),refs.min(axis=0)-this))
     extra=int((diff>0).any(axis=1).sum())
     peak=int(diff.max())
   d=np.abs(base-final)
   row=[mode,pic.stem,n,int(d.max()),found,extra,peak,float(d[:,:,:3].mean())]
   out.writerow(row)
   if n:print(*row)
  print(mode,total,changed,common)
