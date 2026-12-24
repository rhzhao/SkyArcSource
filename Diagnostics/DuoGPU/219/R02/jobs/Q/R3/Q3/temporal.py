from probe import *
import csv
T={(r['scene'],r['time'],int(r['frame'])):r for r in csv.DictReader(open('tracks.csv'))}
def residual(a):
 return a[1:-1]-(a[:-2]+a[2:])/2
def values(a):
 return np.array(a,dtype=np.float64)
def trip(a):
 d=abs(residual(a))
 return d.max(),d.argmax()+1
def table():
 with open('regional.csv','w') as o:
  print('scene,time,frame,mean_y_top_1500,mean_y_bottom_507,water_roi_x,water_roi_y,water_mean_y,water_mae_1,water_mae_24,red_ge_70,blue_band_y_smooth',file=o)
  for (s,t),g in pairs.items():
   prev=None
   for i,(f,z) in enumerate(g.items()):
    a=img(s,t,f)
    m=[v.mean((0,1))@[.299,.587,.114] for v in [a[:1500],a[1500:]]]
    region=['']*5; rcount=''; blue=''
    if s=='Lake':
     x=2320+round(9.5*i+.1*i*i)
     rcount=(red(a[408:464,x-36:x+36])>=70).sum()
    if s=='East' and f<=508:
     v=a[1400:,2060:2100].mean(1); b=v[:,2]-v[:,1]
     median=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(b,3,mode='edge'),7),axis=1)
     if np.all(median[-24:]>4): blue=1400+np.where(median<=4)[0][-1]+1
    if s=='Lake' or (s=='East' and f<=500):
     if s=='Lake': x,y=int(T[s,t,f]['reflection_edge_x'])-144,1320
     else: x,y=2060+9*i,1860
     v=a[y:y+96,x:x+96]
     u=.299*v[:,:,0]+.587*v[:,:,1]+.114*v[:,:,2]
     region=[x,y,u.mean(),'','']
     if prev is not None:
      d=u-prev
      region[3]=np.abs(d).mean()
      region[4]=np.abs(d.reshape(4,24,4,24).mean((1,3))).mean()
     prev=u
    print(s,t,f,*m,*region,rcount,blue,sep=',',file=o)
   o.flush()
def summary():
 for k,g in pairs.items():
  rows=[z for z in csv.DictReader(open('regional.csv')) if (z['scene'],z['time'])==k]
  mt,mb=[values([r[n] for r in rows]) for n in ['mean_y_top_1500','mean_y_bottom_507']]
  y=(mt*1500+mb*507)/2007
  p,i=trip(y)
  print(k,'peak %.5f at %d weighted contributions %.5f %.5f'%(p,min(g)+i,residual(mt)[i-1]*1500/2007,residual(mb)[i-1]*507/2007))
  if k[0]=='Lake' or k[0]=='East':
   for n in ('water_mae_1','water_mae_24'):
    d=values([r[n] for r in rows if r[n]])
    print(n,round(d.mean(),4),round(d.max(),4),d.argmax()+min(g)+1)
   print('size/row',[(r['red_ge_70'] or r['blue_band_y_smooth']) for r in rows])
if __name__=='__main__':
 table()
 summary()
