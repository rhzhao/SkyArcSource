from PIL import Image, ImageChops
import csv,subprocess
from pathlib import Path
import numpy as np
out=Path('final')
out.mkdir(exist_ok=True)
def cmp(u,v):
 if u is v:return [0]*7+['','']
 b=ImageChops.difference(u,v)
 z=b.getbbox(alpha_only=False)
 if z is None:return [0]*7+['','']
 a=np.asarray(b.crop(z))
 d=np.maximum.reduce([a[:,:,i] for i in (0,1,2)])
 y,x=np.unravel_index(d.argmax(),d.shape)
 y,x=int(y+z[1]),int(x+z[0])
 return [np.count_nonzero(d),np.count_nonzero(d>8),np.count_nonzero(d>32),d.max(),x,y,np.count_nonzero(a[:,:,3]),u.getpixel((x,y)),v.getpixel((x,y))]
def show(p,f,t,crop=None):
 dest=out/('crop' if crop else 'thumbs')/p.name/t
 dest.mkdir(exist_ok=True,parents=True)
 arg=['-Z','395'] if not crop else ['-c','200','330','--cropOffset',str(crop[1]-100),str(crop[0]-165)]
 subprocess.run(['sips',*arg,str(p/t/f),'--out',str(dest/f)],check=True,capture_output=True)
with open(out/'check.csv','w') as stream:
 w=csv.writer(stream)
 w.writerow('case,file,id,ms,weather,vis,lib,quality,pair,n,gt8,gt32,peak,x,y,alpha,from,to'.split(','))
 for name in ('Both-weather-2','M04-landing-2','Both-photo-2','Both-motion-2'):
  p=Path('../../run')/name
  dr=list(csv.DictReader(open(p/'diff.csv')))
  files=sorted((p/'A').glob('*.png'))
  assert len(files)*4==len(dr)
  for i,path in enumerate(files):
   f=path.name
   rs=dr[i*4:i*4+4]; key=rs[0]['id']; ms=int(rs[0]['ms'])
   assert key==f.lstrip('L')[:2]
   if '-' in f:assert str(ms)==f.split('-')[1].lstrip('0')
   arms={t:Image.open(p/t/f) for t in ('A','B','repeatAA','repeatBB') if (p/t/f).exists()}
   a,b=arms['A'],arms['B']
   aa,bb=arms.get('repeatAA',a),arms.get('repeatBB',b)
   assert all(o.mode=='RGBA' and o.size==(2853,2007) for o in arms.values())
   for row,(u,v) in zip(rs,[(a,aa),(b,bb),(a,b),(aa,bb)]):
    if row['pair']=='AB2' and len(arms)==2:pass
    else:val=cmp(u,v)
    assert val[:7]==[int(z) for z in list(row.values())[-7:]],(row,val)
    w.writerow([name,f]+list(row.values())+val[7:])
   if ('photo' in name and key not in '01 05 07 10 11 15 21 24 27 31 34 35 38 43 49 52 56'.split()) or ('motion' in name and ms not in (1733,2000,2233)):continue
   for t in arms:
    show(p,f,t)
    if name=='Both-photo-2' and key in ['27','34','15','21']:
     show(p,f,t,{'27':(2093,659),'34':(1469,572),'15':(2680,688),'21':(2265,1385)}[key])
  print(name,len(files),flush=True)
