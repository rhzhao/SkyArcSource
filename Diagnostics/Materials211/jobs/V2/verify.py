from pathlib import Path
import csv
from PIL import Image
import numpy as np
from subprocess import run
r=Path.cwd().parents[1]/'run'
fields='id,ms,weather,vis,lib,quality,pair,n,gt8,gt32,peak,x,y,alpha'.split(',')
with open('verified.csv','w') as outf:
 w=csv.writer(outf)
 w.writerow(['module']+fields+['from','to','before_at_peak','after_at_peak','bbox_changed','bbox_over8','max_count_over8_in_aligned_16x16'])
 for p in sorted(r.glob("M0[1-7]-photo-2")):
  rows=list(csv.DictReader(open(p/'diff.csv')))
  for n in sorted(set(row['id'] for row in rows)):
   arm={t: np.array(Image.open(p/t/(n+'.png'))) for t in ['A','B','repeatAA','repeatBB'] if (p/t/(n+'.png')).exists()}
   assert all(a.shape==(2007,2853,4) for a in arm.values())
   a2='repeatAA' if 'repeatAA' in arm else 'A'
   b2='repeatBB' if 'repeatBB' in arm else 'B'
   m=p.name[:3]
   print(m,n,end=' ',flush=True)
   for k,U,V in [('AA','A',a2),('BB','B',b2),('AB','A','B'),('AB2',a2,b2)]:
    row,=[row for row in rows if row['id']==n and row['pair']==k]
    u,v=arm[U],arm[V]
    if U==V or np.array_equal(u,v):
     value=[0]*7
     aux=['']*5
    else:
     b=np.abs(np.subtract(u,v,dtype='int16'))
     diff=b[:,:,:3].max(2)
     y,x=np.unravel_index(diff.argmax(),diff.shape)
     def box(d):
      j,i=np.where(diff>d)
      return [int(i.min()),int(j.min()),int(i.max()),int(j.max())] if len(j) else []
     j,i=np.where(diff>8)
     ct=int(np.bincount((j//16)*1024+i//16).max()) if len(i) else 0
     value=[np.count_nonzero(diff),len(j),np.count_nonzero(diff>32),diff.max(),x,y,np.count_nonzero(b[:,:,3])]
     aux=[u[y,x,:3].tolist(),v[y,x,:3].tolist(),box(0),box(8),ct]
     if k!='AB' and (diff.max()>2 or n in ['11','04','28','18','42','23']):
      print(k,value[0],aux[:2],end=' ',flush=True)
      for t in set([U,V,'A','B']):
       out=Path('detail')/k/m/t
       out.mkdir(parents=True,exist_ok=True)
       ox=max(0,min(2853-304,int(x)-152)); oy=max(0,min(2007-204,int(y)-102))
       run(['sips','-c','204','304','--cropOffset',str(oy),str(ox),str(p/t/(n+'.png')),'--out',str(out/(n+'.png'))],check=True,capture_output=True)
    assert value==[int(row[q]) for q in fields[-7:]], (value,row)
    w.writerow([m]+[row[q] for q in fields]+[U,V]+aux)
   print(flush=True)
