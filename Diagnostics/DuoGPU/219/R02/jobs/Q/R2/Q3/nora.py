from pathlib import Path
from PIL import Image
import numpy as np, csv,os,collections
root=Path(os.environ["B"])
data=collections.defaultdict(dict)
for row in csv.DictReader(open('nora_locations.csv')):
 a,b=[tuple(map(int,row['rgba_'+i].split())) for i in 'ab']
 data[row["time"],row["file"],row["class_a"],row["class_b"]][int(row['x']),int(row['y'])]=max(abs(l-r) for l,r in zip(a,b))
with open('islands.csv','w') as f:
 w=csv.writer(f);w.writerow("time file a b n max_abs x0 y0 x1 y1".split())
 for key,m in sorted(data.items()):
  comp=[]
  while m:
   seed,v=m.popitem();stack=[seed];members=[seed]
   while stack:
    x,y=stack.pop()
    for i in range(x-1,x+2):
     for j in range(y-1,y+2):
      if (i,j) in m:
       v=max(v,m.pop((i,j)));members.append((i,j));stack.append((i,j))
   comp.append([len(members),v,*map(min,zip(*members)),*map(max,zip(*members))])
  for c in sorted(comp,reverse=True):w.writerow([*key,*c])
with open("bridge.csv","w") as f:
 w=csv.writer(f);w.writerow("time dome_group frame nora_group file n_diff max_abs".split())
 for t in ('Day','Dusk'):
  for g in "KL":
   a=np.asarray(Image.open(root/'Dome'/t/g/'frame-0264.png')).astype(np.int16)
   for h in "KLMNOPQ":
    b=np.asarray(Image.open(root/'Nora'/t/h/'Nora-02.png'))
    d=np.abs(a-b);w.writerow([t,g,264,h,'Nora-02.png',d.any(axis=-1).sum(),d.max()])
