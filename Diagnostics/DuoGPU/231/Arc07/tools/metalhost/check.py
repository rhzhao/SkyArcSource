"""Audit R2 route receipts. Never grant visual or timing equivalence from matching post colour."""
from pathlib import Path
from collections import defaultdict,Counter
import csv,hashlib,json,sys
import numpy as np
from PIL import Image
if not __debug__:raise RuntimeError("verification disabled")
D=Path(__file__).resolve().parents[2];L=D/'maclab';O=D.parents[1]/'228/F406'
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
def write(p,a):
 with p.open('x') as f:
  c=csv.DictWriter(f,fieldnames=a[0].keys());c.writeheader();c.writerows(a)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(p.read_bytes())
five=[211,325,490,565,610]
shared=[211,*range(289,349),490,*range(520,580),610]
rep11=[211,325,490,523,524,525,557,558,559,565,610]
modes={'r2b-f':'F','r2b-hlp':'HLP','r2b-f2':'F','r2b-tile':'TILE','r2b-f3':'F',
 'r2c-f':'F','r2c-hlp':'HLP','r2c-f2':'F','r2p-f':'F','r2p-p1a':'P1A','r2p-p1b':'P1B','r2p-f2':'F',
 'ff8-a':'F','ff8-b':'F','ff123-a':'F','ff123-b':'F','ff123-c':'F'}
st={'F':O/'work/f230/graphics/src/apple/bench219/F/daylight.metal',
 'HLP':D/'tools/hlp/r1/daylight-HLP.metal','FC':D/'jobs/B2/constants/out/daylight-FC.metal'}
def signature(r):return tuple(int(r[x])for x in ('page','first_index','end_index','index_bytes'))
def compact(a):
 seq=[]
 for p,lo,hi,z in a:
  assert 1<=p<=22 and 0<=lo<hi and lo%3==hi%3==0 and z in [2,4]
  if seq and p==seq[-1][0]:
   assert z==seq[-1][3] and lo>=seq[-1][2]
   if lo==seq[-1][2]:lo=seq.pop()[1]
  if seq:assert p>=seq[-1][0]
  seq.append((p,lo,hi,z))
 return tuple(seq)
def check(out):
 commits=[];actions=[];allpics={};keyed=defaultdict(dict)
 known={k:digest(v)for k,v in st.items()};assert known['F'].startswith('d9148967') and known['FC'].startswith('914437cd') and known['HLP'].startswith('8930effa')
 route=read(D/'jobs/A1/p1_table.csv')
 ids={}
 for k,v in [('P1A','A1'),('P1B','B2')]:
  q=[r for r in route if r['arm']==v and r['library']=='daylight']
  assert sorted(int(r['page'])for r in q)==list(range(1,23))and all(r['effective']=='F'and int(r['removed_capabilities'])==0 for r in q)
  ids[k]={int(r['page'])for r in q if r['symbolic_p1']=='P1'}
 assert ids['P1A']==set(range(13,18))and ids['P1B']==set(range(1,23))-{19}
 d3=defaultdict(list)
 for name in ['f','tile']:
  for r in read(D/('jobs/D3/r2/expected_'+name+'.csv')):d3[name,int(r['serial'])].append(signature(r))
 raw={};names={};routemap={};hashes={};sums=[]
 def pin(p):
  hashes[str(p.relative_to(D))]=digest(p);return hashes[str(p.relative_to(D))]
 for name,mode in modes.items():
  p=L/name
  warm=int(name.startswith(('r2b','r2p')));size=8 if name.startswith('ff8')else 1
  serials=rep11 if size==8 else five if warm else shared
  log=D/('logs/'+name+'.log')
  for path in [log,p/'platform.txt',p/'observed.csv',p/'routes.csv',p/'draws.csv']:pin(path)
  txt=log.read_text()
  assert '5038538 triangles'in txt and 'test result: ok. 1 passed; 0 failed;'in txt
  plat=(p/'platform.txt').read_text().splitlines()
  assert plat[:2]==['Apple M5 Pro','Arc07']
  meta=json.loads(plat[3])
  assert meta==json.loads((L/'r2b-f/platform.txt').read_text().splitlines()[3]) and meta['content']=='9000037dfb342b05'and meta['resources']=='b7223c8befd5f07a'and meta['actual']=='F'and 'active=true'in meta['rt']
  a=read(p/'observed.csv');b=read(p/'routes.csv');draws=defaultdict(list)
  for r in read(p/'draws.csv'):draws[int(r['serial']),int(r['rep'])].append(r)
  ident=[(s,j)for s in serials for j in range(warm+size)]
  assert len(a)==len(b)==len(ident)
  assert set(draws)==set((s,j) for s,j in ident if j>=warm)
  assert {x.name for x in p.glob('*.bgra')}=={f'{s}-{j:04d}.bgra' for s,j in ident if j>=warm}
  for r,h,(s,j) in zip(a,b,ident):
   role='warm' if j<warm else 'read'
   assert all((int(e['serial']),int(e['rep']),e['role'],e['library'])==(s,j,role,'2')for e in [r,h])
   assert r['sha']==known['F'] and r['origin']=='F' and r['rt']==r['planar']=='true'
   assert h['mode']==mode and h['shader']==known['FC' if mode.startswith('P1')else 'HLP' if mode=='HLP'else 'F']
   assert int(h['pages'])==22 and int(h['switches'])==2*int(mode.startswith('P1'))
   assert abs(float(r['t'])-((s-1)/30-2))<.00001 and 0<float(r['gpu_start'])<float(r['gpu_end'])
   key=(warm,size,s,j)
   state=tuple(r[k]for k in ['t','uploads','charged','eye_x','eye_y','eye_z','px','py','pz'])
   if key in raw:assert state==raw[key],(name,key,state,raw[key])
   raw[key]=state
   if role=='warm':continue
   items=draws[s,j];pattern=list(map(signature,items));seq=compact(pattern)
   if s in five:assert pattern==d3['tile' if mode=='TILE' else 'f',s]
   if s in routemap:assert seq==routemap[s]
   routemap[s]=seq
   alt=[int(mode=='HLP'or int(r['page'])in ids.get(mode,set())) for r in items]
   assert alt==[int(r['alternate'])for r in items] and int(h['active_draws'])==sum(alt)
   f=p/f'{s}-{j:04d}.bgra';assert f.stat().st_size==1536*1081*4
   fp=pin(f);allpics[name,s,j]=(fp,f)
   actions.append(dict(run=name,mode=mode,serial=s,rep=j,t=r['t'],uploads=r['uploads'],bytes=r['charged'],calls=len(items),alternate=sum(alt),indices=sum(q[2]-q[1] for q in pattern),sha256=fp))
  sums.append(dict(run=name,mode=mode,rows=len(a),reads=len(draws),draws=sum(map(len,draws.values())),alternate=sum(int(h['active_draws']) for h in b if h['role']=='read'),bytes=sum(int(r['charged'])for r in a)))
 print('runs',len(sums),'images',len(allpics),'calls',sum(x['draws']for x in sums))
 def frame(name,s,j):return allpics[name,s,j]
 def compare(l,r,s,i,j):
  h1,f1=frame(l,s,i);h2,f2=frame(r,s,j)
  a=dict(left=l,right=r,serial=s,left_rep=i,right_rep=j,px=0,maxabs=0,dR=0,dG=0,dB=0,dA=0)
  if h1!=h2:
   d=(np.fromfile(f2,np.uint8).astype(np.int16)-np.fromfile(f1,np.uint8)).reshape(1081,1536,4)
   y,x=np.nonzero(d.any(axis=2));assert len(y)>0
   a.update(px=len(y),maxabs=int(abs(d).max()))
   for k,channel in enumerate('BGRA'):a['d'+channel]=int(np.count_nonzero(d[:,:,k]))
   for v,u in zip(y,x):
    db,dg,dr,da=map(int,d[v,u]);signed.append(dict(left=l,right=r,serial=s,left_rep=i,right_rep=j,x=u,y=v,dR=dr,dG=dg,dB=db,dA=da))
  diffs.append(a)
 diffs=[];signed=[]
 for group in [['r2b-f','r2b-hlp','r2b-f2','r2b-tile','r2b-f3','r2p-f','r2p-p1a','r2p-p1b','r2p-f2'],
              ['r2c-f','r2c-hlp','r2c-f2','ff123-a','ff123-b','ff123-c']]:
  j=int(group[0]=='r2b-f')
  for l in group:
   if modes[l]!='F':continue
   for r in group:
    if modes[r]=='F' and group.index(r)<=group.index(l):continue
    for s in (five if j else shared):compare(l,r,s,j,j)
 for s in rep11:
  for name in ('ff8-a','ff8-b'):
   for j in range(8):compare('ff8-a',name,s,0,j)
 checks=Counter()
 for r in diffs:
  if r['px']:checks[r['left'],r['right']]+=r['px']
 print('nonzero',dict(checks))
 write(out/'reads.csv',actions);write(out/'runs.csv',sums);write(out/'pairs.csv',diffs);write(out/'signed.csv',signed)
 replay=read(D/'jobs/E2/pixels.csv');trace=[]
 for i in range(1,6):
  shot='Nora-%02d.png'%i
  def old(v):
   with Image.open(O/'runs'/('r5-day-'+v)/'data'/shot)as im:
    assert im.size==(2853,2007);return np.asarray(im.convert('RGBA'),np.int16)
  delta=old('FT')-old('F')
  y,x=np.nonzero(delta.any(axis=2));original={(int(r['x']),int(r['y'])):tuple(int(r['d'+k]) for k in 'RGBA')for r in replay if r['shot']==shot}
  assert len(y)==len(original)==[28,109,442,1488,0][i-1]and all(tuple(delta[v,u])==original[u,v] for v,u in zip(y,x))
  trace.append(dict(shot=shot,points=len(y),maximum=int(abs(delta).max()),rgba_disagreement=0,mac_join='different-resolution'))
 assert len(replay)==2067
 write(out/'historical.csv',trace)
 (out/'evidence.sha256').write_text(''.join(f'{b}  {a}\n'for a,b in sorted(hashes.items())))
if __name__=='__main__':
 out=D/'analysis'/sys.argv[1];out.mkdir();check(out)
