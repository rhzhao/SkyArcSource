"""Locate outliers in recorded colour buffers. No tags imputed from other runs."""
import csv,sys,hashlib,io,collections,json
from pathlib import Path
import numpy as np
from reconcile import D,A,digest,raw,manifest,table
assert __debug__ and sys.dont_write_bytecode
def get(f,h):
 b=raw(f);assert digest(b)==h
 return b
def rows(b):return list(csv.DictReader(io.StringIO(b.decode())))
s=A/'n6final-formal'
z=manifest(s/'results.sha256','6cb2e88a66cafc7a7a272cfa2c8ecc1d410cf3dadbf994c1012d419a819f80fe')
a=manifest(A/'w5final-repeat/results.sha256','adca00695127987c29d5cab4f6e764fa619443f38d0712d7ba53525d1691c754')
old=rows(get(A/'inputs01/fields.csv','d5090b238e241b112f180e497f847d86a3bff9c9fd1715cddeb2709b5d8060f8'))
of=rows(get(A/'inputs01/frames.csv','eb6c59a4f716270f6adc6150bf1080690122a50508812da63d5a7122095a8c8a'))
dest=A/'loc6v2';assert dest.resolve()==dest and not dest.exists()
runs=['n61-F','obs1-F','i03','i04']
def key(r):return (r['run'],int(r['serial']),int(r['rep']))
def keep(r):return r['run']in runs and int(r['serial'])in (322,575)
meta={key(r):r for r in table(z,'frames')+table(a,'frames')+of if keep(r)}
assert len(meta)==20
stream=collections.defaultdict(dict);frames=[];images={};sources={}
def signed(w):return [int(x)for x in w]
for r in table(z,'fields')+table(a,'fields')+old:
 if not keep(r):continue
 src=D/r['path'];h=r.get('sha',r.get('sha256'));b=get(src,h);t=r['tag']
 k=key(r);assert t not in stream[k] and len(b)==int(r['bytes'])
 sources[r['path']]=stream[k][t]=h
 if t in ('main','post'):
  images[k,t]=np.frombuffer(b,'u1').reshape(1081,1536,4)[:,:,[2,1,0,3]].astype('i2')
 if t=='mainZ'and k==('n61-F',575,0):
  depth=np.frombuffer(b,'<f4').reshape(1081,1536)
common='globals rev tiles traffic fine cloud shadow leaves planar'.split()
assert len(sources)==256 and stream.keys()==meta.keys()
def reference(keys):
 # A run's main and post must match jointly. No per-channel mixing.
 assert set(keys)==set(range(4))
 counts=collections.Counter(keys.values())
 keep=[k for k,v in keys.items()if counts[v]>len(keys)//2]
 assert len(keep)>=3,'no strict joint majority'
 return min(keep)
assert reference({3:'x',1:'y',2:'x',0:'x'})==0
assert reference({3:'y',1:'y',2:'y',0:'x'})==1
for bad in [('x','x','y','y'),('a','b','c','d'),('a','a','a'),((1,1),(1,2),(1,2),(2,2))]:
 try: reference(dict(enumerate(bad)))
 except AssertionError: pass
 else: raise AssertionError('invalid majority accepted')
anchors={sn:reference({rep:tuple(stream['n61-F',sn,rep][t]for t in ('main','post'))for rep in range(4)})for sn in (322,575)}
assert anchors=={322:0,575:1}
for k in sorted(stream):
 r,sn,rep=k
 u=stream[k];anchor=('n61-F',sn,anchors[sn]);ref=stream[anchor];m=meta[k]
 assert set(u.keys())==set(common+['main','post']+([]if r=='i03'else ['mainZ','planarZ']))
 assert m['draws']==meta[anchor]['draws']
 def eq(t):return int(u[t]==ref[t])if t in u else ''
 row=dict(run=r,serial=sn,rep=rep,ref_run=anchor[0],ref_rep=anchor[2],draws=m['draws'],uploads=m['uploads'],charged=m.get('charged',m.get('bytes')),leaf=m.get('leaf',m.get('leaf_rerender')),**{t:eq(t)for t in [*common,'mainZ','planarZ']})
 for t in ('main','post'):
  arr=images[k,t]-images[anchor,t];dif=np.max(np.abs(arr),axis=2)
  row[t]=int(np.count_nonzero(dif));row[t+'_peak']=int(dif.max());row[t+'_sha']=u[t]
 assert all(row[t]==1 for t in common)
 if r!='i03':assert row['mainZ']==row['planarZ']==1
 frames.append(row)
def components(pts):
 left=set(pts);groups=[]
 while left:
  q=[left.pop()];result=set(q)
  while q:
   x,y=q.pop()
   for u in ((x+dx,y+dy) for dx in (-1,0,1) for dy in (-1,0,1)):
    if u in left:left.remove(u);q.append(u);result.add(u)
  groups.append(result)
 return sorted(groups,key=lambda g:(-len(g),min(g)))
assert list(map(len,components({(0,0),(1,1),(4,5)})))==[2,1]
def coords(m):return {(int(x),int(y))for y,x in zip(*np.nonzero(m))}
def extent(g):return [min(x for x,y in g),min(y for x,y in g),max(x for x,y in g),max(y for x,y in g)]
points=[];summ=[];check=table(z,'rgba');clusters=[]
for sn,k0,k1 in [(575,0,1),(322,1,0)]:
 assert k1==anchors[sn]
 for t in ('main','post'):
  first=images[('n61-F',sn,k0),t];other=images[('n61-F',sn,k1),t]
  # Outlier minus matching reference, so 322 and 575 can each be inspected in that order.
  delta=first-other;peak=np.abs(delta).max(axis=2);assert not np.any(delta[:,:,3])
  prev=images[('i03',sn,0),t]-images[('i04',sn,0),t]
  pts=coords(peak);previous=coords(np.any(prev,axis=2))
  assert pts
  # Check every signed component, including alpha, against the independently sealed per-pair reader.
  expected={(int(r['x']),int(r['y'])):[(1 if k0>k1 else -1)*int(r['d'+v])for v in 'RGBA']for r in check if r['group']=='n61-F'and int(r['serial'])==sn and r['left']=='n61-F_0' and r['right']=='n61-F_1'and r['channel']==t}
  assert {p:signed(delta[p[1],p[0]])for p in pts}==expected
  prior=collections.Counter()
  for x,y in pts&previous:prior['same_signed'if signed(delta[y,x])==signed(prev[y,x])else 'other_signed']+=1
  comp=components(pts);frozen=collections.Counter()
  for ci,g in enumerate(comp,1):
   x0,y0,x1,y1=extent(g)
   clusters.append(dict(serial=sn,channel=t,component=ci,size=len(g),left=x0,top=y0,right=x1,bottom=y1,peak=max(int(peak[y,x])for x,y in g)))
   for x,y in sorted(g,key=lambda p:(p[1],p[0])):
    d=signed(delta[y,x]);val=int(peak[y,x]);label='1'if val==1 else '2-4'if val<=4 else '5-15'if val<=15 else '16-63'if val<=63 else '64+'
    frozen[label]+=1
    points.append(dict(serial=sn,layer=t,rep=k0,reference=k1,x=x,y=y,component=ci,size=len(g),peak=val,band=label,dR=d[0],dG=d[1],dB=d[2],dA=d[3],odd=' '.join(map(str,first[y,x])),ref=' '.join(map(str,other[y,x])),depth=float(depth[y,x])if (sn,t)==(575,'main')else'',overlaps_i03_i04=int((x,y)in previous)))
  summ.append(dict(serial=sn,layer=t,rep=k0,reference=k1,points=len(pts),peak=int(peak.max()),components=len(comp),single=sum(len(g)==1 for g in comp),largest=len(comp[0]),extent=extent(pts),bands=frozen,prior=len(previous),overlap=len(pts&previous),prior_sign=prior))
assert [(r['points'],r['peak'])for r in summ][:2]==[(333,132),(1216,113)]
def fit(row):return tuple(row[k]for k in ('main','main_peak','post','post_peak'))
assert len(frames)==20
for row in frames:
 k=key(row)
 assert fit(row)=={('n61-F',322,1):(1,54,9,20),('obs1-F',322,2):(2,1,4,1),('n61-F',575,0):(333,132,1216,113),('i03',575,0):(4,1,12,6)}.get(k,(0,0,0,0)), k
dest.mkdir()
for tag,data in [('frames',frames),('points',points),('components',clusters)]:
 with (dest/(tag+'.csv')).open('x',newline='')as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
(dest/'summary.json').write_text(json.dumps(summ,indent=2,ensure_ascii=False)+'\n')
(dest/'raw.sha256').write_text(''.join(f'{h}  {p}\n'for p,h in sorted(sources.items())))
(dest/'results.sha256').write_text(''.join(f'{digest(raw(p))}  {p.name}\n'for p in sorted(dest.iterdir())))
for s0 in summ:print(s0)

