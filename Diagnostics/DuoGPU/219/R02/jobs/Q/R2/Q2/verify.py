from audit import *
from collections import defaultdict,Counter
def read(name):
 return list(csv.DictReader(open(name+'.csv')))
pairs=read('pairs');verified=read('verified');points=read('points')
assert len(pairs)==550 and len(verified)==330 and len(groups)==98
assert len(set((r['label'],r['file']) for r in verified))==330
assert sorted(int(r['index_ordinal']) for r in verified)==list(range(1,331))
assert all(r['alpha_range']=='(255, 255)' for r in verified)
sha={(r['label'],r['file']):r['pixel_sha256'] for r in verified}
assert all((sha[(r['scene']+'/'+r['time']+'/'+r['a'],r['file'])]==sha[(r['scene']+'/'+r['time']+'/'+r['b'],r['file'])])==(r['diff']=='0') for r in pairs)
assert all(len(set(sha[(s+'/'+t+'/'+l,f)] for l in g))<=2 for (s,t,f),g in groups.items())
coords=defaultdict(list)
for r in points:coords[r['scene'],r['time'],r['file']].append((int(r['x']),int(r['y']),int(r['max'])))
assert len(coords)==16
for k,z in coords.items():
 a,b=[next(r[col][0] for r in points if (r['scene'],r['time'],r['file'])==k) for col in ['a_labels','b_labels']]
 A=np.asarray(get(k,a));Bimg=np.asarray(get(k,b))
 same=[r for r in pairs if (r['scene'],r['time'],r['file'])==k and int(r['diff'])>0]
 total=0
 for y in range(0,2007,128):
  delta=np.abs(A[y:y+128].astype('int16')-Bimg[y:y+128])
  total+=int(delta.sum())
  m=delta.max(axis=2);yy,xx=np.nonzero(m)
  assert [(int(x),int(j+y),int(m[j,x])) for j,x in zip(yy,xx)]==[p for p in z if y<=p[1]<y+128]
 for r in same:
  assert int(r['diff'])==len(z) and int(r['max'])==max(q[2] for q in z)
  assert float(r['mae_rgb'])==round(total/(3*2853*2007),8)
  for n in (2,4,8,16,32,64,128):
   assert int(r['ge'+str(n)])==sum(q[2]>=n for q in z)
 print(k,len(z),'OK')
print('Verified 330 hashes, 550 pair classes, 16 nonzero maps checked by signed int16 NumPy subtraction. No disagreement.')
