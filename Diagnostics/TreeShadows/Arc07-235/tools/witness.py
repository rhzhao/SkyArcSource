from pathlib import Path
import csv,sys
import numpy as np
D=Path(__file__).resolve().parents[1]
h=3073
label=sys.argv[1]
def src(s):return D/'shots'/f'repeated-{s}-{label}'
elev=np.fromfile(src("day")/"height.bin",'<f4').reshape(h,h)
views=list(csv.DictReader((D/'checks/photo-plan.csv').open()))
def survey(x,z):
 u,v=np.clip(x/16+1536,0,3071.9999),np.clip(z/16+1536,0,3071.9999)
 a,b=u.astype(int),v.astype(int);f,g=u-a,v-b
 lo=elev[b,a];hi=elev[b+1,a+1];r=elev[b,a+1];d=elev[b+1,a]
 return np.where(f+g<=1,lo+(r-lo)*f+(d-lo)*g,hi+(d-hi)*(1-f)+(r-hi)*(1-g))
world = float(elev.max())
with open(D/'checks'/f'rays-{label}.csv','w') as f:
 wr=csv.writer(f)
 wr.writerow(['period','view','x','y','z','bed','horizon_above_receiver','independent_above_receiver','caster_x','caster_y','caster_z','horizontal_m','shadow_test'])
 for t,d in [('day',[.63,.92,.42]),('dusk',[-.46,.162,-1])]:
  sun=np.array(d)/np.linalg.norm(d)
  ch=0 if t=="day" else 2
  raw=np.fromfile(src(t)/'horizon.bin',np.uint8).reshape(h,h,4)
  whole=(raw[:,:,ch]*256.+raw[:,:,ch+1])/12.-512.
  assert not np.count_nonzero(raw[:,:,2-ch:4-ch])
  for v in views:
   if not v['tx'] or v['stage']!='A1236' or v['period']!=t or v['view'] in ['nora','parked','departure']:continue
   x,z=map(float,[v['tx'],v['tz']]);bed=float(survey(np.array(x),np.array(z)))
   y=max(bed,0.)
   if v['view'] in ('lake','canoes'): y=max(y,738.)
   r=np.arange(0.25,min(40000.,(world+5.-y)/sun[1]),.5)
   r=r[(abs(x+r*sun[0])<24576)&(abs(z+r*sun[2])<24576)]
   terrain=survey(x+r*sun[0],z+r*sun[2])
   zmax=terrain-r*sun[1]-y
   k=zmax.argmax()
   a,b=np.floor([x/16+1536,z/16+1536]).astype(int)
   u,w=(x/16+1536)%1,(z/16+1536)%1
   q=whole[b:b+2,a:a+2]
   val=float(np.array([1-w,w])@q@np.array([1-u,u]))-y
   s='occluded' if zmax[k]>2.25 else ('transition' if zmax[k]>.25 else 'open')
   row=[t,v['view'],x,y,z,bed,val,zmax[k],x+r[k]*sun[0],terrain[k],z+r[k]*sun[2],r[k]*np.linalg.norm(sun[[0,2]]),s]
   wr.writerow([round(x,3) if isinstance(x,float) else x for x in row])
   if v['view'] in ('freighter','tender','marina','island','lee','lake','mooring'):print(t,v['view'],f'bed {bed:.2f} map {val:.2f} independent {zmax[k]:.2f} at {r[k]:.1f}m')
