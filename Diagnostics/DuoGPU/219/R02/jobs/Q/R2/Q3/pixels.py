import numpy as np, os,csv,collections,itertools
from PIL import Image
from pathlib import Path
root=Path(os.environ['B'])
groups=collections.defaultdict(dict)
for r in csv.DictReader(open('verified.csv')):
 s,t,g=r['label'].split('/')
 groups[s,t,r['file']][g]=r['decoded_sha256']
with open("pairs.csv","w") as f,open("nora_locations.csv","w") as loc:
 w=csv.writer(f);w.writerow('scene time file a b n_diff max_abs x0 y0 x1 y1 max_x max_y alpha_diff'.split())
 z=csv.writer(loc);z.writerow('time file class_a class_b x y rgba_a rgba_b'.split())
 for (s,t,file),m in sorted(groups.items()):
  def read(g):return np.asarray(Image.open(root/s/t/g/file))
  data={}; memo={}
  for g,h in itertools.combinations(m,2):
   key=m[g],m[h]
   if key[::-1] in memo:key=key[::-1]
   if key not in memo:
    a,b=read(g),read(h)
    if np.array_equal(a,b):vals=[0,0]+['']*6+[0]
    else:
     d=np.abs(a.astype('int16')-b);y,x=np.where(d.any(axis=-1));i=np.argmax(d[y,x].max(axis=-1))
     vals=[len(x),d.max(),x.min(),y.min(),x.max(),y.max(),x[i],y[i],np.count_nonzero(d[:,:,3])]
     names=[''.join(c for c in m if m[c]==m[j]) for j in (g,h)]
     print(s,t,file,*names,*vals,flush=True)
     if len(x)<100000:
      for u,v in zip(x,y):z.writerow([t,file,*names,u,v,*[' '.join(map(str,img[v,u])) for img in (a,b)]])
    memo[key]=vals
   w.writerow([s,t,file,g,h]+memo[key])
