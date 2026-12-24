from pathlib import Path
import os,numpy as np,csv,sys,math
from PIL import Image
temp=Path(os.environ['TEMP_ROOT'])
out=Path(os.environ['DEL'])
src=Path(os.environ['D'])/'src/159'
poses={r['id']:r for r in csv.DictReader((out/'data/poses.csv').open())}
grade=np.fromfile(src/'graphics/assets/atlas148/grade.f32','<f4').reshape(322,292,2)
def camera(idx):
 r=poses[idx];p=np.array([float(r[k]) for k in 'xyz'])
 a,b=np.radians([float(r[k]) for k in ('yaw','pitch')])
 forward=np.array([np.sin(a)*np.cos(b),np.sin(b),-np.cos(a)*np.cos(b)])
 right=np.array([np.cos(a),0,np.sin(a)])
 up=np.cross(right,forward)
 return p-36*forward,forward,right,up
def ray(idx,x,y):
 eye,f,r,u=camera(idx)
 return eye,f+np.expand_dims((x+.5-1426.5)/1003.5,-1)*np.tan(np.radians(21.5))*r-np.expand_dims((y+.5-1003.5)/1003.5,-1)*np.tan(np.radians(21.5))*u
def water(x,y,level):
 eye,d=ray('40',x,y);return eye+d*np.expand_dims((level-eye[1])/d[...,1],-1)
volumes=np.fromfile(temp/'volumes.bin','<f4').reshape(-1,8)
if __name__=='__main__':
 for x,y in [(2230,780),(2253,814),(2373,784),(2210,705),(2240,793),(2240,830)]:
  p=water(x,y,19.6);i,j=round((p[0]-64)/16),round((p[2]+5536)/16)
  print(x,y,p,grade[j,i],water(x,y,0))
 print('40',camera('40'))
 print(volumes[(np.abs(volumes[:,0]-1934)<100)&(np.abs(volumes[:,2]+2108)<100)&(volumes[:,3]>16)])
def oldgrid(o,sun,vol):
  # Project an oriented shell to its receiver. Same slab test as city_query.
  t=np.full((*o.shape[:-1],),1150.); hit=np.full(t.shape,-1)
  for j,row in enumerate(vol):
    x,y,z,dx,dy,dz,a,b=row
    A=np.array([[a,0,b],[0,1,0],[-b,0,a]])
    org=(o-row[:3])@A.T;d=A@sun;iv=np.where(d>=0.,1.,-1.)/np.maximum(np.abs(d),1.e-6)
    e=row[3:6]; p=(-e-org)*iv; q=(e-org)*iv
    lo=np.minimum(p,q).max(-1);hi=np.maximum(p,q).min(-1)
    mask=(lo>.58)&(lo<t)&(lo<=hi); t[mask]=lo[mask];hit[mask]=j
  return t,hit
def windows():
 for idx,xx,yy,h in [('06',440,1660,22.75),('06',530,1560,22.75),('16',2000,1500,22.75),('40',2360,770,19.6)]:
  eye,v=ray(idx,xx,yy)
  print(idx,xx,yy,eye+(h-eye[1])/v[1]*v)
