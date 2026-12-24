from pathlib import Path
import csv,os,itertools
from PIL import Image
import numpy as np
from collections import defaultdict
b=Path(os.environ['B'])
def read(s,d,l,n):
 return np.asarray(Image.open(b/s/d/l/n))
frames=list(csv.reader(open('equivalence.csv')))[1:]
assert len(frames)==98
with open('allpairs.csv','w') as f:
 w=csv.writer(f);w.writerow(['series','period','file','a','b','changed','max'])
 for s,d,n,eq in frames:
  lut={l:i for i,c in enumerate(eq.split()) for l in c}
  data={l:read(s,d,l,n) for l in sorted(lut)}
  for a,c in itertools.combinations(data,2):
   A=data[a];C=data[c]
   ys,xs=np.nonzero(A.view('uint32')[...,0]!=C.view('uint32')[...,0])
   assert bool(len(ys))==(lut[a]!=lut[c])
   peak=int(abs(A[ys,xs].astype('int16')-C[ys,xs]).max()) if len(xs) else 0
   w.writerow([s,d,n,a,c,len(xs),peak])
  f.flush()
