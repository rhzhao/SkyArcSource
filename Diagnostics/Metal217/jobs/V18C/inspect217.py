from pathlib import Path
import csv,sys,os
J=Path(__file__).resolve().parent
M=J.parents[1]/'duo-now'
R=M/'runs'
P=M.parents[1]/'Sprint217/phone217'
def read(d,f='flight'):
 with (d/(f+'.csv')).open() as fi:return list(csv.DictReader(fi))
def group(g):
 prefix={'s':'sun01','d':'dusk01','S':'testS1','D':'testD1'}[g]
 h=[p for p in P.glob(('nora-' if g.isupper() else '')+'photos-217-*/data') if read(p)[0]['period']==str(int(g.lower()=='d'))]
 assert len(h)==1
 return h+[R/(prefix+str(i))/'data' for i in range(1,4)]
def mac(g):return [M/('mac-rc'+str(i)+v)/'data' for i in (1,2) for v in (['lake0','lake1','lake2'] if g=='l' else list('abcd'))]
def paths(g):return group(g) if g in 'sdSD' else mac(g)
if __name__=='__main__':
 import hashlib
 for g in 'sdSDlm':
  ds=paths(g)
  print(g,[p.parent.name for p in ds])
  for p in sorted(ds[0].glob('*.png')):
   key=[]
   for d in ds:
    f=d/p.name
    key.append(hashlib.sha256(f.read_bytes()).digest())
   print(p.stem,''.join(str(key.index(x)) for x in key))
