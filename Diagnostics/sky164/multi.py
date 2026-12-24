import numpy as np,csv
from pathlib import Path
p=Path('/tmp/sky164')
d=Path('reports/apple164')
def sample(r,f):return np.fromfile(p/('capture-'+r)/f,np.uint8).reshape(-1,4)
with open(d/'motion-repeat.csv','w') as out:
 w=csv.writer(out); w.writerow('view frame rep changed_pixels same_as_any_163_repeat different_from_all_163_repeats worst_outside_163_range max_abs_channel_delta pixels_over_8'.split())
 for old in sorted((p/'capture-before').glob('*.bgra')):
  f=old.name
  b=sample('before',f)
  for i,c in enumerate(['deliver','deliver2'],1):
   a=sample(c,f); m=np.any(a!=b,axis=1); n=m.sum(); eq=over=peak=worst=0
   if n:
    refs=np.stack([b[m]]+[sample(r,f)[m] for r in ['before2','before3','before4']]).astype(np.int16); x=a[m].astype(np.int16)
    eq=np.any((x==refs).all(axis=-1),axis=0).sum()
    delta=np.abs(x-refs[0]).max(axis=-1)
    peak=delta.max(); over=np.sum(delta>8)
    worst=np.maximum(0,np.maximum(x-refs.max(axis=0),refs.min(axis=0)-x)).max()
   w.writerow([*old.stem.split('-'),i,n,eq,n-eq,worst,peak,over])
