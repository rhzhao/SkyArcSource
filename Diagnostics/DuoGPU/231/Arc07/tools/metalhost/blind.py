"""Make a blind packet. No scaling, lossy compression, annotation, cropping or selective omission."""
from pathlib import Path
from check import D,L,O,read,write,digest,Image,shared,five,sha
import random,json,os,shutil,subprocess
if not __debug__:raise RuntimeError('checks disabled')
blind=L/'blind';pri=L/'private'
if blind.exists() or pri.exists():raise RuntimeError('packet must be new')
blind.mkdir();pri.mkdir()
r=random.Random(202612210327)
ex=read(D/'analysis/lab2a/reads.csv')
pins={(row['run'],int(row['serial']),int(row['rep'])):row['sha256']for row in ex}
def src(name,s,k=1):return L/name/f'{s}-{k:04d}.bgra'
def old(name,i):return O/'runs'/('r5-day-'+name)/'data'/('Nora-%02d.png'%i)
cards=[]
for s in five:
 for m,a,b in [('T','r2b-f2','r2b-tile'),('H','r2b-f','r2b-hlp'),('n','r2p-f','r2p-p1a'),('w','r2p-f','r2p-p1b')]:
  cards.append((m,s,src(a,s),src(b,s)))
for i,s in enumerate(five,1):cards.append(('z',s,old('F',i),old('FT',i)))
for s in [296,524,558,565]:
 cards.append(('f',s,src('r2c-f',s,0),src('ff123-b' if s==296 else 'r2c-f2',s,0)))
cards.append(('f',325,src('ff8-a',325,0),src('ff8-a',325,4)))
r.shuffle(cards)
plan=[]
def add(m,s,a,b,suite,seq,flip):
 idx='%03d'%(len(plan)+1)
 left,right=(b,a)if flip else(a,b)
 plan.append(dict(id=idx,m=m,s=s,group=suite,seq=seq,L=str(left),R=str(right),flip=flip,ext='.png' if suite=='K'else'.bgra'))
for m,s,a,b in cards:add(m,s,a,b,'K',0,r.choice([True,False]))
motion=[(m,b,start)for m,b in [('h','r2c-hlp'),('b','r2c-f2')] for start in (289,520)]
r.shuffle(motion)
for i,(m,b,start) in enumerate(motion):
 flip=r.choice([True,False])
 for j in range(60):
  s=start+j;add(m,s,src('r2c-f',s,0),src(b,s,0),'M'+str(i+1),j+1,flip)
assert len(plan)==270
write(pri/'order.csv',plan)
index=[]
for item in plan:
 idx=item['id']
 out=dict(id=idx,group=item['group'],seq=item['seq'])
 for side in ['L','R']:
  p=Path(item[side])
  file=blind/(idx+'-'+side+item['ext'])
  assert not file.exists() and p.is_file() and not p.is_symlink()
  if p.suffix=='.bgra':
   assert p.stat().st_size==1536*1081*4
   a,b=map(int,p.stem.split('-'));assert pins[p.parent.name,a,b]==digest(p)
   w,h=1536,1081
   if file.suffix=='.png':
    raw=p.read_bytes(); im=Image.frombytes('RGBA',(w,h),raw,'raw','BGRA')
    im.save(file,compress_level=2)
    with Image.open(file)as q: assert q.tobytes('raw','BGRA')==raw
   else:
    os.clonefile(p,file) if hasattr(os,'clonefile') else subprocess.run(['/bin/cp','-c',str(p),str(file)],check=True)
    assert digest(file)==pins[p.parent.name,a,b] and p.stat().st_ino!=file.stat().st_ino
  else:
   w,h=2853,2007;shutil.copyfile(p,file);assert digest(p)==digest(file)
   with Image.open(file) as im:assert im.size==(w,h)
  out[side]=file.name;out[side+'_sha']=digest(file)
  out['width']=w;out['height']=h
 index.append(out)
write(blind/'index.csv',index)
print('complete',len(index),digest(blind/'index.csv'),digest(pri/'order.csv'))
