from audit import *
from itertools import combinations
entries=[line.split() for line in open('checked.tsv')]
groups=collections.defaultdict(dict)
for path,s,v,k in entries[32:]:
 a,b,c,d=path.split('/')
 groups[a,b,c][d]=v
for t in ['Day','Dusk']:
 for a,b,c in groups:
  if t!=b: continue
  print(a,b,c,' '.join(k for k in 'KLMNOPQR' if groups['Scene1',t,k]==groups[a,b,c]))
 for i in range(1,7):
  d=f'DYN-{i:02}.png'
  reps={}; 
  for c in 'KLMNOPQR':
   v=groups['Scene1',t,c][d]
   if v not in reps:reps[v]=c
  ims={c:np.asarray(Image.open(B/f'Scene1/{t}/{c}/{d}')) for c in reps.values()}
  for u,w in combinations(ims,2):
   diff=np.max(np.abs(ims[u].astype(np.int16)-ims[w]),axis=2)
   y,x=np.nonzero(diff)
   j,k=np.unravel_index(np.argmax(diff),diff.shape)
   print(t,d,u+w,len(x),*[int(r) for r in (x.min(),y.min(),x.max(),y.max(),diff[j,k],k,j)],flush=True)
