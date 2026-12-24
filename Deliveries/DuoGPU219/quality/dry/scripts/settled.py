from common import *
import numpy as np
folder=D/'rolls/dry-search02'
region=folder/'map'
positions=rows(folder/'src/sites8.csv')
points=np.array([[float(v['dx']),float(v['dz'])]for v in positions])+np.array([1822.297119140625,-2633.638916015625])
shells=np.fromfile(region/'settled.raw','<f4').reshape(-1,12).astype(float)
extras=np.fromfile(region/'extras.raw','<f4').reshape(-1,3).astype(float)
before=np.fromfile(region/'before.raw','<f4').reshape(-1,3,3).astype(float)
assert len(shells)==4852 and len(extras)==4866 and len(before)==261980
assert all(np.isfinite(a).all() for a in (shells,extras,before))
reach=np.hypot(shells[:,3],shells[:,5])+np.hypot(4.2493453,7.8186622)+8.
low=before.min(axis=1);high=before.max(axis=1)
def rank(z):
 return min(float(z['min_feature_margin']),float(z['struct_buffer_local']),float(z['settled_m']),float(z['extras_m']),20.)-float(z['relief_span'])*10-abs(float(z['dy']))*.6-abs(float(z['distance'])-(65. if z['kind']=='near' else 500.))*.1
for v,(x,z) in zip(positions,points):
 m=(np.hypot(shells[:,0]-x,shells[:,2]-z)-reach).min()
 other=np.hypot(extras[:,0]-x,extras[:,2]-z).min()-40.
 v['settled_m']=round(m,4);v['extras_m']=round(other,4)
 v['rank2']=round(rank(v),6)
 assert (int(v['dx']),int(v['dz']))!=(320,384) or m < -16
 shortlist=[]
for kind in ('near','far'):
 pool=[v for v in positions if v['kind']==kind and min(v['settled_m'],v['extras_m'])>1.]
 pool.sort(key=lambda x:-x['rank2'])
 for v in pool[:100]:
  x,z=float(v['dx']),float(v['dz'])
  mask=(high[:,0]>=1813.93+x-2.5)&(low[:,0]<=1831.32+x+2.5)&(high[:,2]>=-2637.82+z-2.5)&(low[:,2]<=-2628.77+z+2.5)
  v['mesh_boxes']=int(mask.sum())
  v['tall_boxes']=int((mask&(high[:,1]>(float(v['terrain_max'])+.5))).sum())
  shortlist.append(v)
 print(kind,len(pool),sum(v.get('tall_boxes')==0 for v in pool))
 for v in [z for z in pool if z.get('tall_boxes')==0][:3]:print(*[v[k] for k in ('dx','dz','dy_bits','relief_span','mesh_boxes','tall_boxes','extras_m','settled_m','rank2')])
output(region/'settled.csv',positions)
output(region/'shortlist.csv',shortlist)
