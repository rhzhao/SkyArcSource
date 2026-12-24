from pathlib import Path
from PIL import Image
import numpy as np,csv
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
J=D/'jobs/V03'
def bg(run,letter,i,m=False):
 d=D/'jobs/DYN/out'/run
 w,h=map(int,open(d/'dims.csv').readlines()[1+int(m)].strip().split(',')[1:])
 name=list(csv.DictReader(open(d/'frames.csv')))
 file=next(x['file'] for x in name if x['scene']==letter and x['file'].startswith(f'{letter}-{i:02}-'))
 f=d/(file+('-mirror' if m else '')+'.bgra')
 assert f.stat().st_size==w*h*4
 return np.memmap(f,'u1','r',shape=(h,w,4))
def readout(tag,src,arr):
 f=J/(tag+'.png')
 print(f.name, src)
 Image.fromarray(arr).save(f,compress_level=1)
def sample(run,i,letters,m=False,step=None,roi=None):
 for letter in letters:
  a=bg(run,letter,i,m)
  s=step or max(1,a.shape[1]//350)
  x,y,w,h=roi or (0,0,a.shape[1],a.shape[0])
  readout('dyn-%02d-%s-%s%s%s'%(i,run,letter,'-mirror' if m else '', ('-r%d-%d'%(x,y) if (x,y)!=(920,380) and (x,y)!=(490,780) else '-crop') if roi else ''),a.filename,a[y:y+h:s,x:x+w:s,2::-1].copy())
def check(tag,a,b,x,y,w,h):
 p=a[y:y+h,x:x+w].copy();q=b[y:y+h,x:x+w].copy()
 v=np.abs(p.astype('i2')-q).max(axis=2); r,c=np.where(v>0)
 print(tag,'n',len(c),'peak',v.max(),'sample',[(int(j+x),int(i+y),list(map(int,p[i,j])),list(map(int,q[i,j]))) for i,j in list(zip(r,c))[:10]])
def survey(q,rev,i,repeat=''):
 s=D/'survey'/(f'B-A-{q}-photo-vis1' if rev else f'A-B-{q}-photo-vis0')
 rec=next(x for x in csv.DictReader(open(s/'diff.csv')) if int(x['id'])==i and x['pair']==(repeat or 'AB'))
 for key in (['A','B'] if not repeat else ['repeat'+repeat]):
  f=s/key/('%02d.png'%i)
  with Image.open(f) as im:
   x,y=int(rec['x']),int(rec['y'])
   z=im.width//365
   print(q,rev,i,key,im.size,(x,y),im.getpixel((x,y)))
   readout('photo-%02d-q%d-%s-%s'%(i,q,'rev' if rev else 'fwd',key),f,np.asarray(im)[::z,::z,:3].copy())
if __name__=='__main__':
 sample('q1-rt',0,'AE')
 sample('q1-rt',11,'E')
 sample('q1-rt2',0,'BCD')
 sample('q1-rt2',11,'E')
 sample('q2-rt1',0,'A')
 sample('q2-rt1',6,'C')
 for i,letters in [(0,'ABCD'),(1,'AB'),(3,'A'),(5,'ACE'),(6,'C'),(7,'ABCE'),(8,'AE'),(9,'AD')]:
  sample('q2-rt2',i,letters)
 for i,letters in [(0,'ABC'),(9,'AD')]:sample('q2-rt2',i,letters,True)
 sample('q2-rt2',0,'AD',False,1,(2110,1230,360,270))
 sample('q2-rt2',0,'ABC',False,2,(920,380,620,800))
 sample('q2-rt2',9,'AD',False,1,(490,780,400,210))
 for r in ('q1-rt','q1-rt2'): check(r,bg(r,'E',0),bg(r,'E',11),1054,342,5,3)
 check('C06',bg('q2-rt1','C',6),bg('q2-rt2','C',6),645,788,80,48)
 check('D08',bg('q2-rt2','A',8),bg('q2-rt2','D',8),604,903,1,1)
 for i in [14,28]:
  for q in [1,2]:
   for rev in [False,True]:survey(q,rev,i)
 for q,rev,i,repeat in [(1,True,41,'AA'),(2,False,11,''),(2,False,16,'AA'),(2,True,21,'AA'),(2,False,27,''),(2,False,41,'AA'),(1,False,53,'')]:
  survey(q,rev,i)
  if repeat:survey(q,rev,i,repeat)
