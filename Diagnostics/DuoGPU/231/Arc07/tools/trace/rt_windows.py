from metalio import *
import numpy as np
import sys,statistics as stats
T=np.load(M/'rt/time_ns.npy',mmap_mode='r')
P=np.load(M/'rt/pct.npy',mmap_mode='r')
assert len(T)==len(P)==7469905 and np.diff(T).min()>0
A=M/'join2'
q=read(A/'parts.csv')
assert all(int(x['lo'])<int(x['hi'])for x in q)
p=[x for x in q if x['eligible']=='True']
# No same-lane overlap permitted for the RT observation. Whole-device scope cannot be localized by caller.
def overlap(vec):
 prev=0;n=0;total=0
 for item in sorted(vec,key=lambda x:int(x['lo'])):
  s,e=int(item['lo']),int(item['hi'])
  if s<prev:n+=1;total+=min(prev,e)-s
  prev=max(prev,e)
 return n,total
for c in ('Fragment','Vertex'):print(c,overlap([r for r in p if r['channel']==c]))
result=[]
for z in p:
 u,v=map(int,(z['lo'],z['hi']))
 a,b=np.searchsorted(T,[u,v])
 n=b-a
 if n<2:continue
 # fixed nominal interval verified from emitted timestamps. Never bridge a trace hole.
 vals=P[a:b];times=T[a:b];gaps=np.diff(times)
 covered=np.minimum(2750,gaps).sum()+min(v-int(times[-1]),2750)
 r=dict(**z,samples=n,elapsed_us=(v-u)/1000,coverage=covered/(v-u),maxgap=int(gaps.max()),mean=float(np.mean(vals)),nonzero=float(np.mean(vals>0)),p95=float(np.quantile(vals,.95)))
 result.append(r)
dest=M/sys.argv[1];dest.mkdir();write(dest/'rtparts.csv',result)
keep=[]
for window,lo,hi in [('town',7.37,9.6),('east',16.3,17.3),('dome',8.6,9.6),('zero',7.37,8.6),('port',6.18,7.18),('lake',14.3,15.3),('roof',17.8,18.8)]:
 for chan in ['Fragment','Vertex']:
  for stage in ['Survey and flight','Planar reflection','Edge AA and grade','MetalFX_Scale','MetalFX_Sharpen']:
   total=[x for x in result if lo<=float(x['t'])<hi and x['stage']==stage and x['channel']==chan]
   # same channel windows, fixed 99 percent sample coverage minimum. Boundary gaps left missing.
   rows=[x for x in total if x['coverage']>=.99]
   if not rows:continue
   ac=np.array([x['mean']for x in rows])
   s=dict(window=window,stage=stage,channel=chan,intervals=len(total),eligible=len(rows),samples=sum(x['samples'] for x in rows),p25=np.percentile(ac,25),median=np.median(ac),p75=np.percentile(ac,75),maximum_gap_us=max(x['maxgap']for x in total)/1000)
   if window in ('town','east')and chan=='Fragment':print(window,stage,len(rows),len(total),round(s['median'],3),round(s['p25'],3),round(s['p75'],3))
   keep.append(s)
write(dest/'summary.csv',keep)
