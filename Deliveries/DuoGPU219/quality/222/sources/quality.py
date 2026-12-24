"""Frozen input and RGB/alpha per-channel envelope. No editing or registration."""
from common import *
import argparse
import numpy as np
from PIL import Image
from collections import defaultdict
def rgb(path):
 with Image.open(path) as im:
  require(im.mode in ('RGB','RGBA') and im.size==(2853,2007),'image dimensions or format')
  return np.array(im.convert('RGBA'))
def peak(d):
 i=int(d.argmax());y,x,c=np.unravel_index(i,d.shape);v=int(d[y,x,c])
 return int(np.count_nonzero(d.max(axis=2))),v,('' if v==0 else f'{x},{y},{"RGBA"[c]}')
def group(g):
 a=[]
 for p in sorted(g.glob('*/complete.json')):
  b=p.parent
  m=load(b/'run.json'); stamp=load(p)
  require(m['run']==stamp['run'] and m['mode'] in ('nora-photos','photos') and sha(b/'run.json')==stamp['hashes']['run.json'],'mixed image set')
  for f in sorted((b/'data').glob('*.png')):
   h=stamp['hashes']['data/'+f.name];require(h==sha(f),'image receipt')
   a.append((m['period'],m['quality'],f.name,m['arm'],m['run'],f,h))
 require(a,'empty set '+str(g))
 return a
def check(source,others,include,minimum):
 ref=defaultdict(list);candidates=defaultdict(list)
 for g in source:
  for p,q,img,arm,run,f,h in group(g):
   require(arm=='A','reference is not original')
   ref[(p,q,img)].append((run,f,h))
 for g in others:
  for p,q,img,arm,run,f,h in group(g):
   require((p,q,img) in ref,'no reference '+str((p,q,img)))
   candidates[(p,q,img)].append((arm,run,f,h))
 result=[]
 for (p,q,img),refs in sorted(ref.items()):
  require(len(set(r[0] for r in refs))==len(refs)>=minimum,'reference count')
  hashes=dict((v[2],v[1]) for v in refs)
  base=refs[0][2]
  prev=sorted((D/'images/A218'/('day','dusk')[p]).glob('*/'+img)) if include and p<2 and q==1 else []
  if include and img!='Nora-05.png':require(len(prev)==2,'previous captures missing')
  rows=[('A',v[0],v[1],v[2]) for v in refs]+[('218',f.parent.name,f,sha(f)) for f in prev]+candidates[p,q,img]
  exact=all(h==base for a,run,f,h in rows)
  zero=(0,0,'')
  if not exact:
   original=rgb(refs[0][1]).astype(np.int16)
   lo=original.copy();hi=original.copy()
   for h,file in hashes.items():
    if h!=base:
     arr=rgb(file)
     np.minimum(lo,arr,out=lo);np.maximum(hi,arr,out=hi)
   count,maxdif,where=peak(hi-lo)
  else:count,maxdif,where=zero
  for arm,run,f,h in rows:
   d=extra=zero;n8=0
   if h!=base:
    arr=rgb(f).astype(np.int16)
    d=peak(np.abs(original-arr))
    if h not in hashes:
     delta=np.maximum(0,np.maximum(lo-arr,arr-hi))
     extra=peak(delta);n8=int(np.count_nonzero(delta.max(axis=2)>8))
   result.append(dict(period=p,q=q,image=img,arm=arm,run=run,reference=refs[0][0],a_samples=len(refs),a_hashes=len(hashes),a_unstable=count,a_peak=maxdif,a_at=where,changed=d[0],peak=d[1],at=d[2],beyond=extra[0],excess=extra[1],position=extra[2],over8=n8,sha256=h,base_sha=base,path=str(f)))
 return result
def main():
 p=argparse.ArgumentParser()
 p.add_argument('build',type=int);p.add_argument('label');p.add_argument('--base',nargs='+',required=True);p.add_argument('--compare',nargs='*',default=[]);p.add_argument('--previous',action='store_true');p.add_argument('--min',dest='minimum',type=int,default=5)
 a=p.parse_args();root=D/'frames'/f'b{a.build}'/'images'
 x=check([root/slug(i) for i in a.base],[root/slug(i) for i in a.compare],a.previous,a.minimum)
 dest=D/'images'/f'b{a.build}';dest.mkdir(exist_ok=True)
 file=dest/(slug(a.label)+'.csv')
 output(file,x)
 for arm in sorted(set(v['arm'] for v in x)):
  z=[r for r in x if r['arm']==arm]
  print(arm,len(z),'variable-base poses',sorted(set((r['period'],r['image'],r['a_unstable'],r['a_peak']) for r in z if r['a_unstable']))[:12],'outside',sum(r['beyond'] for r in z),'peak',max(r['excess'] for r in z),'exact sha',sum(r['sha256']==r['base_sha'] for r in z))
 print(file,sha(file))
if __name__=='__main__':main()
