"""Retest S11 against B, isolating the single shared atmospheric term."""
import sys,subprocess
from run import ROOT,D
assert D==ROOT/'stock'
def issue(key,mode,q,ids,tag):
 p=D/'run'/f'{key}-{mode}-{q}-{tag}'
 if not (p/'ok').exists():
  assert not p.exists()
  subprocess.run([sys.executable,'-Bu','run.py',f'{key}:{mode}:{q}:{ids}:{tag}'],check=True)
if __name__=='__main__':
 ids='27,20,21,28,13,06,07,14,09,23,10,24'
 a='BBXvsXBB'
 b='MixS11XvsXMixS11'
 x='BBXvsXMixS11'
 y='MixS11XvsXBB'
 for q in [2,1]:
  issue(x,'photo',q,ids+',32,42,49,56','fog')
 for q in [2,1]:
  for k in (a,y,x,b):
   issue(k,'time',q,'27,20,21,28,13,23','fog')
 for k in (a,y,x):
  issue(k,'stages',2,'27,20,21,28,13,23','fog')
 for k in [y,x]:
  issue(k,'time',2,'27,20,21,28,13,23','fog2')
