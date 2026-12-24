"""No time data, no same-pixel attribution across layers, diagnostics only."""
from pathlib import Path
from collections import defaultdict,Counter
from itertools import combinations
import csv,hashlib,json,sys
import numpy as np
if not __debug__:raise RuntimeError('need checks')
D=Path(__file__).resolve().parents[2];L=D/'maclab';out=D/'analysis'/sys.argv[1];out.mkdir()
def rows(p):
 with p.open()as f:return list(csv.DictReader(f))
def save(p,rows,keys):
 with (out/p).open('x')as f:
  w=csv.DictWriter(f,fieldnames=keys.split());w.writeheader();w.writerows(rows)
def hash_(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def obs(p):return [{k:v for k,v in x.items() if k not in ['cpu_ms','gpu_start','gpu_end','gpu_ms']} for x in rows(p/'observed.csv')]
def pic(name,stage,s):return L/name/(''if stage=='post' else stage)/f'{s}-0000.bgra'
base=L/'r2c-f';orig=obs(base)
ids=[211,*range(289,349),490,*range(520,580),610]
assert len(ids)==123 and [int(x['serial'])for x in orig]==ids
raw={};hashes={};log=[];mats=[];pixels=[];roll=[]
def pin(p):
 digest=hash_(p);hashes[str(p.relative_to(D))]=digest;return digest
full=['stage1-'+x for x in 'abc']
allruns=['r2c-f','r2c-f2','ff123-a','ff123-b','ff123-c','stage1-ref1',*full,'stage1-ref2']
layers={'planar':(541,768),'main':(1081,1536),'post':(1081,1536)}
for name in allruns:
 p=L/name;file=D/'logs'/(name+'.log')
 pin(file);txt=file.read_text()
 assert '5038538 triangles'in txt and 'test result: ok. 1 passed; 0 failed;'in txt
 for info in ['draws.csv','platform.txt','routes.csv']:
  assert pin(p/info)==hash_(base/info),(name,info)
 pin(p/'observed.csv');assert obs(p)==orig
 for layer,(h,w) in layers.items():
  if name not in full and layer!='post':continue
  expected={pic(name,layer,s)for s in ids};assert set(next(iter(expected)).parent.glob('*.bgra'))==expected
  for s in ids:
   f=pic(name,layer,s)
   assert f.stat().st_size==h*w*4
   raw[name,layer,s]=pin(f)
for layer,(h,w)in layers.items():
 arm=full if layer!='post'else allruns
 for s in ids:
  pool=Counter(raw[name,layer,s]for name in arm);assert len(pool)>0
  log.append(dict(layer=layer,serial=s,repeats=len(arm),unique=len(pool),largest=max(pool.values()),hash_groups='|'.join('+'.join(n for n in arm if raw[n,layer,s]==k)for k in pool)))
  for l,r in combinations(arm,2):
   key=dict(layer=layer,serial=s,left=l,right=r)
   px=0;peak=0
   if raw[l,layer,s]!=raw[r,layer,s]:
    d=(np.fromfile(pic(r,layer,s),np.uint8).astype(np.int16)-np.fromfile(pic(l,layer,s),np.uint8)).reshape(h,w,4)
    y,x=np.nonzero(d.any(axis=2));px=len(x);peak=int(np.max(abs(d)))
    for v,u in zip(y,x):
     db,dg,dr,da=map(int,d[v,u]);pixels.append(dict(**key,x=u,y=v,dR=dr,dG=dg,dB=db,dA=da))
   mats.append(dict(**key,px=px,peak=peak))
for l,r in combinations(full,2):
 for s in ids:
  obs_layer={layer:next(x['px']for x in mats if (x['layer'],x['serial'],x['left'],x['right'])==(layer,s,l,r))for layer in layers}
  roll.append(dict(left=l,right=r,serial=s,**obs_layer))
save('groups.csv',log,'layer serial repeats unique largest hash_groups');save('comparisons.csv',mats,'layer serial left right px peak')
save('points.csv',pixels,'layer serial left right x y dR dG dB dA');save('triples.csv',roll,'left right serial planar main post')
(out/'pins.sha256').write_text(''.join(f'{b}  {a}\n'for a,b in sorted(hashes.items())))
print('n',len(raw),len(mats),'groups',[(x['layer'],x['serial'],x['unique'],x['largest'])for x in log if x['unique']>1][:32])
print('taps', [x for x in roll if x['planar']+x['main']+x['post']][:8])
