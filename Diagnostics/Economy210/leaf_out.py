from pathlib import Path
import os,csv,numpy as np,statistics as st,collections
d=Path(os.environ['D']);r=Path(os.environ['R'])
rows=list(csv.DictReader(open(d/'leaf/raw.csv')))
assert len(rows)==16*4*4*48
data=collections.defaultdict(list); todo=collections.Counter()
for x in rows:
 a=x['arm'];i=x['id'];k=int(x['k']);rep=int(x['rep']);m=int(x['mask'])
 assert x['stream']=='0'
 assert a not in ('P','M') or m&2==0
 if rep:
  data[i,a,rep].append(float(x['gpu_ms']))
  todo[i,a]+=int((m&2)!=0)
get=lambda a,i,k:np.fromfile(d/f'leaf/{a}/{i}-{k:04}.bgra',dtype=np.uint8).reshape(1081,1536,4)[:,:,:3].astype(np.int16)
with (r/'leaf.csv').open('w')as f:
 w=csv.writer(f); w.writerow(['id','arm','original_leaf_updates_144','gpu_ms_on','gpu_ms_clear','saved_ms','rounds_positive_3','check_frames','pixels_max','gt8_max','peak','gt8_in_replay_vs_static'])
 for i in sorted(set(t['id'] for t in rows)):
  for a,b in ['BP','RM']:
   frame=range(48) if i in ['09','23'] else [24]
   delta=[]
   for k in frame:
    diff=np.abs(get(a,i,k)-get(b,i,k)).max(2)
    delta.append([(diff>0).sum(),(diff>8).sum(),diff.max()])
   def base(a):return np.array([st.median(data[i,a,j])for j in range(1,4)])
   x=base(a);y=base(b)
   diff0=np.abs(get(a,i,24)-np.fromfile(d/f'photo/{a}/{i}-0001.bgra',dtype=np.uint8).reshape(1081,1536,4)[:,:,:3]).max(2)
   w.writerow([i,a,todo[i,a],round(st.median(x),4),round(st.median(y),4),round(st.median(x-y),4),sum(x>y),len(frame),*np.max(delta,axis=0),int((diff0>8).sum())])
