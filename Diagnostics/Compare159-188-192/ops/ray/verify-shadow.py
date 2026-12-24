from screen import *
import pandas as pd
data=out/'data'
files=[pd.read_csv(k+'.csv',dtype={'id':str}) for k in ('probe','layer2','all-probe')]
f=files[0].copy()
for i,k in enumerate(('layer2','all'),1):
 assert f.iloc[:,:14].equals(files[i].iloc[:,:14])
 f[k+'_tri_d']=files[i].tri_d
 f[k+'_tri_class']=files[i].tri_class
f['scope']=np.where(f.id=='40',np.where(f.part==7,'lake','non-water'),np.where(f.x.between(401,509)&f.y.between(1602,1738),'inside','outside'))
def smooth(a,b,x):
 t=((x-a)/(b-a)).clip(0,1)
 return t*t*(3-2*t)
def gain(dist):
 return .94*(1-smooth(966.,1150.,dist))*(1-smooth(2250.,3250.,f.camera_distance))
ix=((f.world_x+24576)//64).astype(int)
iz=((f.world_z+24576)//64).astype(int)
f['box']=f.box_d<1150
f['box_attenuation']=gain(f.box_d)
for i,k in enumerate(('tri','layer2_tri','all_tri'),1):
 packed=np.fromfile(temp/f'bounds-{i}.bin','<f4').reshape(768,768,4)[iz,ix,2:].astype(np.uint32)
 limit=np.where(f.id=='06',packed[:,0]&4095,packed[:,1]>>12).astype(float)
 f[k+'_maxY']=limit-8
 f[k+'_rejected']=f.world_y>=limit-8
 f[k+'_active']=(f[k+'_d']<1150)&(~f[k+'_rejected'])
 f[k+'_attenuation']=np.where(f[k+'_rejected'],0.,gain(f[k+'_d']))
 print(k,'rejected',int(f[k+'_rejected'].sum()),'hit rejected',int(((f[k+'_d']<1150)&f[k+'_rejected']).sum()))
for i in ['06','40']:
 for mode in ('native','balanced'):
  for build in (188,159,192):
   if build==192 and i=='40': continue
   src='matched' if mode=='native' and build==159 else 'originals'
   a=np.asarray(Image.open(out/f'{src}/{build}/{mode}/{i}.png'))[:,:,:3]
   r=f[f.id==i]
   f.loc[r.index,mode+'_'+str(build)]=a[r.y,r.x].mean(1)
for m in ('native','balanced'):f[m+'_diff']=f[m+'_188']-f[m+'_159']
f.to_csv(data/'shadow-extended.csv',index=False,float_format='%.6f')
rows=[]
for (i,s,part,old,now,plus,full),a in f.groupby(['id','scope','part','box','tri_active','layer2_tri_active','all_tri_active']):
 row=dict(id=i,region=s,part=part,box=int(old),mobile=int(now),plus2=int(plus),full=int(full),points=len(a),median_camera_m=a.camera_distance.median(),
          old_strength=a.box_attenuation.median(),mobile_strength=a.tri_attenuation.median(),extra_strength=a.layer2_tri_attenuation.median(),
          native_mean=a.native_diff.mean(),native_med=a.native_diff.median(),balanced_mean=a.balanced_diff.mean(),balanced_med=a.balanced_diff.median(),
          native_gt8=(a.native_diff>8).sum(),balanced_gt8=(a.balanced_diff>8).sum())
 rows.append(row)
pd.DataFrame(rows).to_csv(data/'shadow-receivers.csv',index=False,float_format='%.6f')
day=f[f.id=='06'];print('day',len(day),day.part.value_counts().to_dict())
print('extra outside box',day[(~day.box)&(day.layer2_tri_active)].groupby(['scope','part']).size().to_dict())
print('day inside',day[(day.scope=='inside')&day.box].groupby(['part','layer2_tri_active'])['native_diff'].agg(['count','median','mean']).round(2))
print('max self 192',abs(day.native_188-day.native_192).max())
r=f[f.scope=='lake']
print('receiver shade',r.box_attenuation.min(),r.box_attenuation.max(),r[r.box].box_attenuation.median())
e=[]
for x in range(2275,2406):
 g=r[r.x==x].sort_values('y')
 for target,col in [('box','box'),('triangle','tri_active')]:
    y=int(g[g[col]].y.max())
    t=g[g.y.between(y-6,y+7)]
    assert len(t)==14 and np.all(np.diff(t.y)==1)
    for mode in ('native','balanced'):
      for v in (188,159):
        a=t[mode+'_'+str(v)].to_numpy()
        d=np.diff(a)
        p=int(np.argmax(d))
        jump=round(float(d[p]),5)
        e.append(dict(id='40',x=x,prediction=target,y=y,mode=mode,build=v,edge=y+p-6,delta=p-6,peak=jump,
             near=int(abs(p-6)<=1),gt15=int(abs(p-6)<=1 and jump>1.5),gt3=int(abs(p-6)<=1 and jump>3),exact=int(p==6)))
e=pd.DataFrame(e)
e.to_csv(data/'shadow-edges-both.csv',index=False)
print(e.groupby(['prediction','mode','build'])[['near','gt15','gt3','exact']].sum())
print(e.groupby(['prediction','mode','build'])[['peak']].median())
