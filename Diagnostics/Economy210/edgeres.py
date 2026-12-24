import numpy as np,os,csv,pathlib
d=pathlib.Path(os.environ['D'])
r=pathlib.Path(os.environ['R'])
with (r/'water.csv').open('w')as f:
 w=csv.writer(f)
 w.writerow(['id','arm','probe','x','y','r','g','b','green_step','baseline_gt8'])
 for i in [8,22]:
  for a in 'ERBMP':
   y=790
   for k,folder in [(-1,'photo'),(0,'edge0'),(2,'edge2'),(3,'edge3'),(4,'edge4')]:
    v=np.fromfile(d/folder/a/f"{i:02}-000{int(k<0)}.bgra",dtype=np.uint8).reshape(1081,1536,4)[:,:,2::-1].astype(int)
    if k<0:base=v
    diff=(np.abs(v-base).max(2)>8).sum()
    for x in [529,530]:
     w.writerow([f'{i:02}',a,k,x,y,*v[y,x],v[y,530,1]-v[y,529,1],diff])
