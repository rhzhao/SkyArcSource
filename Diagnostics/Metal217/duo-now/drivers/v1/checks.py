"""Offline-only checks. Check both the requested arm and the state used for each observation."""
from pathlib import Path
import csv,hashlib,sys,re,os,json,statistics
def table(path):
 with path.open()as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def view(d,arm,q=1,expected=None,p=None,mode='nora-photos'):
 f=table(d/'flight.csv'); a=table(d/'route218.csv')
 assert len(f)==len(a)>0
 assert set(x['arm'] for x in a)=={arm}
 assert [int(x['serial']) for x in a]==list(range(1,len(f)+1))
 if expected:assert len(a)==expected
 assert all(row['status']=='4' and int(row['rt'])==1 and int(row['quality'])==q and int(row['fx'])==(q==1) and int(row['interrupted'])==0 and int(row['low_power'])==0 for row in f)
 if p is not None: assert all(int(row['period'])==p for row in f)
 dims={tuple(int(r[x])for x in ['w','h','out_w','out_h'])for r in f}
 assert len(dims)==1
 lib=sorted({int(v['library'])for v in a})
 for row,x in zip(f,a):
  per=int(row['period'])
  valid=1 if q==2 else [2,3,1,4][per]
  assert int(x['library']) in ([1,4]if per==3 and q==1 else [valid]),(lib,valid,x,row['id'])
  assert int(x['candidates'])<=int(x['batches']) and int(x['candidate_tris'])<=int(x['tris'])
  assert int(x['hidden_sea'])+int(x['planar'])<=1
 if mode.startswith('nora'):
  trace=table(d/'nora.csv')
  assert len(trace)==len(a)
  for r,x in zip(trace,a):
   assert r['aircraft']=='Arc07' and (x['serial'],x['uploads'],x['charged'],x['planar'])==(r['serial'],r['uploads'],r['charged_bytes'],r['planar'])
 total={k:sum(int(t[k]) for t in a) for k in ('batches','candidates','tris','candidate_tris','hidden_sea','planar','uploads','charged')}
 if arm not in ('SEA','B','BC'): assert total['hidden_sea']==0
 if arm not in ('C','BC'):assert total['batches']==total['candidates']==total['tris']==0
 elif mode.startswith('nora'):assert total['candidates']>0
 return dict(arm=arm,rows=len(a),size=next(iter(dims)),libs=lib,**total)
def images(i,j,idx):
 import numpy as np
 from PIL import Image
 def original(d):
  with Image.open(d/(idx+'.png')) as x:return np.asarray(x.convert('RGB')).astype(np.int16)
 a=original(i);b=original(j)
 assert a.shape==b.shape
 diff=np.abs(a-b)
 m=diff.max(axis=2)
 y,x=np.unravel_index(np.argmax(m),m.shape)
 return dict(id=idx,pixels=int((m>0).sum()),over2=int((m>2).sum()),over8=int((m>8).sum()),max=int(m.max()),x=int(x),y=int(y),mae=float(diff.mean()),rms=float(np.sqrt(np.mean(diff.astype(np.float64)**2))))
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False))
