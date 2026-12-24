import os,csv,sys,hashlib,math,statistics as st
from pathlib import Path
from PIL import Image
import numpy as np
D=Path(__file__).resolve().parents[1];SH=D/'shots'
def rows(p):
 return list(csv.DictReader(p.open()))
def readim(p):
 with Image.open(p) as im:
  assert im.size==(1536,1081)
  return np.array(im.convert('RGB'),dtype='int16')
def images(d):
 assert (SH/d/'complete.txt').is_file()
 return {r['view']:(r,next((SH/d).glob(f"{int(r['id']):02}-*.png"))) for r in rows(SH/d/'photos.csv')}
def stat(d):
 a=rows(SH/d/'flight.csv')
 if a:
  x=[float(r['gpu_ms']) for r in a]; assert min(x)>0
  return [d,len(x),round(st.mean(x),3),round(st.median(x),3),round(sorted(x)[math.ceil(len(x)*.95)-1],3),round(st.mean(float(r['wall_ms']) for r in a),3),sum(int(r['stream']) for r in a)]
def compare(a,b,out):
 ia,ib=images(a),images(b)
 s1,s2=stat(a),stat(b)
 if s1:print(s1)
 if s2:print(s2)
 with open(out,'w') as f:
  w=csv.writer(f);w.writerow(['baseline','new','view','base_file','new_file','changed_pixels','atleast_8','darker8','lighter8','peak','mean_abs','signed_luma','cx_darker','cy_darker','max_x','max_y'])
  for v,(q,y) in ib.items():
   if v not in ia:continue
   p,x=ia[v];assert all(q[k]==p[k] for k in ('time','world_x','world_y','world_z','view_projection')),(p,q)
   d=readim(y)-readim(x)
   dm=np.abs(d).max(axis=2);light=(d[:,:,0]*.2126+d[:,:,1]*.7152+d[:,:,2]*.0722)
   n,m=np.nonzero(light<=-8);wgt=-light[n,m]
   cy,cx=np.unravel_index(dm.argmax(),dm.shape)
   row=[a,b,v,x.name,y.name,int((dm>0).sum()),int((dm>=8).sum()),len(m),int((light>=8).sum()),dm.max(),round(float(np.abs(d).mean()),6),round(float(light.mean()),6),round(np.average(m,weights=wgt)) if len(m) else '',round(np.average(n,weights=wgt)) if len(n) else '',cx,cy]
   print(v,*row[5:12])
   w.writerow(row)
if __name__=='__main__':
 a,b=sys.argv[1:3]
 compare(a,b,D/'checks'/f'{a}_vs_{b}.csv')
