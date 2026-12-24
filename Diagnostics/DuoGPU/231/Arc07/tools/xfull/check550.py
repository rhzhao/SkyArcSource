"""Compare controls on a single host, preserving input evidence and signed differences."""
from pathlib import Path
import sys,csv,itertools,hashlib
from collections import Counter
import numpy as np
if not __debug__: raise RuntimeError("requires assertions")
D=Path(__file__).resolve().parents[2]; L=D/'maclab'
S=(D/'jobs/X2/out/x2_daylight.metal')
F='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
X='67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
out=D/'analysis'/sys.argv[1];out.mkdir()
pins={}; seen=[]; pairs=[]; pts=[]; rows=[]
def pin(f):
 assert f.is_file() and f.resolve()==f
 h=hashlib.sha256(f.read_bytes()).hexdigest()
 path=str(f.relative_to(D))
 assert pins.setdefault(path,h)==h
 return h
def read(f):
 pin(f)
 with f.open() as inp:return list(csv.DictReader(inp))
def emit(f,r):
 with (out/f).open('x') as o:
  w=csv.DictWriter(o,list(r[0]));w.writeheader();w.writerows(r)
def frozen(f):
 pin(f)
 for row in f.read_text().splitlines():
  key,path=row.split('  ',1); assert pin(D/path)==key,path
frozen(L/'xfull-lock.sha256')
assert pin(S)==X
assert pin(D/'work/labfull/graphics/src/apple/pilot231.metal')==X
mask={int(r['serial']):int(r['f32_px']) for r in read(D/'jobs/D2/r3/raster123.csv')}
ref=L/'stage1-a'
model=read(ref/'draws.csv')
def obs(f):
 return [{k:v for k,v in r.items()if k not in ['cpu_ms','gpu_ms','gpu_start','gpu_end']} for r in read(f/'observed.csv')]
def signature(f):
 return [tuple(r[k]for k in ['serial','page','first_index','end_index','index_bytes','alternate'])for r in f]
def images(root,kind,s):
 return root/('' if kind=='post' else kind)/f'{s}-0000.bgra'
layout={'main':(1081,1536),'planar':(541,768),'post':(1081,1536)}
def batch(prefix,variants,serials):
 hashes={}; dirs={};base=None
 for k in variants:
  a=k[0]
  name=prefix+'-'+k;root=L/name;dirs[k]=root
  log=D/'logs'/f'{name}.log';pin(log)
  text=log.read_text()
  assert text.count('test result: ok. 1 passed; 0 failed;')==1 and '5038538 triangles' in text
  assert pin(root/'platform.txt')==pin(ref/'platform.txt')
  actual=read(root/'switch.csv');rt=read(root/'routes.csv');ds=read(root/'draws.csv');ob=obs(root)
  for t in (actual,rt,ob):assert [int(r['serial'])for r in t]==serials
  assert signature(ds)==signature([r for r in model if int(r['serial'])in serials])
  assert all(r['rep']=='0'and r['alternate']=='0'for r in ds)
  if base is None:base=ob
  assert ob==base
  if len(serials)>=93:assert ob==obs(ref)[:len(serials)]
  for i,s in enumerate(serials):
   assert list(actual[i].values())==[str(s),a,str(a in 'CDN').lower(),str(a in 'DN').lower(),str(a in 'CD').lower(),str(i+1 if a!='F'else 0),X if a!='F'else F]
   assert rt[i]==dict(serial=str(s),rep='0',role='read',mode='F',library='2',shader=F,pages='22',active_draws='0',switches='0')
   assert [ob[i][t]for t in ('role','library','origin','sha','rt','planar')]==['read','2','F',F,'true','true']
   for ch,(h,w)in layout.items():
    f=images(root,ch,s)
    assert f.stat().st_size==h*w*4
    hashes[k,s,ch]=pin(f)
    rows.append(dict(group=prefix,process=k,actual=a,serial=s,layer=ch,bytes=h*w*4,draws=sum(r['serial']==str(s)for r in ds),uploads=ob[i]['uploads'],charged=ob[i]['charged'],sha=hashes[k,s,ch]))
  for ch in layout:
   assert set(images(root,ch,serials[0]).parent.glob('*.bgra'))=={images(root,ch,s)for s in serials}
 for a,b in itertools.combinations(variants,2):
  for s in serials:
   for ch,(h,w)in layout.items():
    px=peak=0; sign='';bbox=''
    if hashes[a,s,ch]!=hashes[b,s,ch]:
     def img(k):return np.fromfile(images(dirs[k],ch,s),'u1').reshape(h,w,4)
     delta=img(b).astype('i2')-img(a)
     yy,xx=np.nonzero(np.any(delta,axis=-1));px=len(xx)
     peak=int(np.abs(delta).max())
     sign=hashlib.sha256(delta[:,:,[2,1,0,3]].astype('<i2').tobytes()).hexdigest()
     bbox=f'{xx.min()} {yy.min()} {xx.max()} {yy.max()}'
     if 'N' not in (a,b):
      for y,x in zip(yy,xx):
       pts.append(dict(group=prefix,a=a,b=b,serial=s,layer=ch,x=x,y=y,**dict(zip(['dR','dG','dB','dA'],delta[y,x,[2,1,0,3]]))))
    pairs.append(dict(group=prefix,a=a,b=b,serial=s,layer=ch,px=px,peak=peak,bbox=bbox,signed_rgba16=sign))
    if a=='F1' and b=='N':
     assert (px>0)==(ch!='planar' and mask[s]>0)
     seen.append(dict(group=prefix,serial=s,layer=ch,px=px,peak=peak,cpu_facade_px=mask[s],status='no projected samples' if not mask[s] else ('control mirror' if ch=='planar' else 'activated')))
 print(prefix,len(variants),len(serials),sum(bool(p['px'])for p in pairs if p['group']==prefix and 'N'not in(p['a'],p['b'])))
frozen(L/'xmotion-lock.sha256')
frozen(L/'x550-lock.sha256')
batch('x550a',['F1','B','C','D','F2','N'],[550])
batch('x550b',['F1','D','C','B','F2'],[550])
batch('x550c',['F1','B','C','D','F2'],[211,*range(289,349),490,*range(520,551)])
batch('xfull01' ,['F1','B','C','D','F2','N'],[325])
batch('xfull02',['F1','D','C','B','F2','N'],[211,325,490,565,610])
if len(sys.argv)>2:
 for spec in sys.argv[2:]:
  name,labels=spec.split(':')
  batch(name,labels.split(','),[211,*range(289,349),490,*range(520,580),610])
emit('frames.csv',rows);emit('pairs.csv',pairs);emit('negative.csv',seen)
if pts:emit('points.csv',pts)
pin(Path(__file__).resolve())
(out/'inputs.sha256').write_text(''.join(f'{h}  {f}\n'for f,h in sorted(pins.items())))
