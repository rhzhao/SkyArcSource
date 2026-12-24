import csv,hashlib,itertools,io
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
b=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/blind/01')
idx=b/'index.csv'
assert hashlib.sha256(idx.read_bytes()).hexdigest()=='c302d11b57616184b7642c7b99dd0afc3e331f07c96c239feed9bade9a2c65b2'
rows=list(csv.DictReader(idx.open()))
def read(r):
 raw=(b/r['label']/r['file']).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==r['sha256']
 im=Image.open(io.BytesIO(raw))
 assert im.mode=='RGBA' and im.size==(2853,2007)
 im.load()
 return im
def write(file,fields,items):
 with open(file,'w',newline='') as fp:
  w=csv.writer(fp); w.writerow(fields.split()); w.writerows(items)
def pos(a):
 y,x=np.unravel_index(a.argmax(),a.shape)
 return (int(x),int(y))
def main():
 data={}; ids=[]; adj=[]; pixels=[]; quick=[]
 for lab,rr in itertools.groupby(rows,key=lambda r:r['label']):
  group,key=lab.rsplit('/',1)
  rrs=list(rr)
  movie=group.startswith(('East','Dome'))
  if movie:
   start=251 if group.startswith('Dome') else 489
   assert [r['file'] for r in rrs]==[f'frame-{i:04d}.png' for i in range(start,start+30)]
  print(lab,flush=True)
  prev=None;older=None;series=[];seq=[]
  for j,r in enumerate(rrs):
   f=r['file']; im=read(r)
   h=hashlib.sha256(im.tobytes()).hexdigest()
   ids.append([lab,f,r['sha256'],h,im.getchannel('A').getextrema()])
   data.setdefault((group,f),{})[key]=h
   if not movie:continue
   n=start+j
   a=np.asarray(im.convert('L'),dtype=np.int16)
   seq.append(np.array(im.resize((96,68)).convert('L'),dtype=np.int16))
   if key=='K':series.append(im.resize((304,214)))
   if prev is not None:
    d=np.abs(a-prev)
    adj.append([lab,n-1,n,a.mean(),(a-prev).mean(),d.mean(),(d>32).sum(),(d>96).sum(),d.max(),*pos(d)])
   if older is not None:
    c=np.minimum(np.abs(prev-older),d)
    c[(np.abs(a-older)>8)]=0
    tile=(c[:1984,:2816]>32).reshape(31,64,44,64).sum((1,3))
    quick.append([lab,n-1,(c>32).sum(),(c>96).sum(),c.max(),*pos(c),tile.max(),*(x*64 for x in pos(tile))])
   older,prev=prev,a
  if movie:
   for i,x in enumerate(seq):
    for j in range(i+1,len(seq)):
     pixels.append([lab,start+i,start+j,np.abs(x-seq[j]).mean()])
   if series:
    sheet=Image.new('RGB',(1520,6*232))
    draw=ImageDraw.Draw(sheet)
    for j,im in enumerate(series):
     x,y=j%5*304,j//5*232
     draw.text((x+3,y+1),f'{group} {start+j}',fill='white')
     sheet.paste(im,(x,y+18))
    sheet.save('tmp/'+group.replace('/','-')+f'-{start:04d}-{start+29:04d}.png')
 write('verified.csv','label file png_sha256 rgba_sha256 alpha',ids)
 write('adjacent.csv','label from to meanY shiftY MAE gt32 gt96 max x y',adj)
 write('return.csv','label center gt32 gt96 max x y tile_gt32 tileX tileY',quick)
 write('distance.csv','label first second smallMAE',pixels)
 pairs=[]
 for (g,f),m in data.items():
  print(g,f,len(set(m.values())),flush=True) if 'Nora' in g else None
  lookup={}; imgs={}
  if len(set(m.values()))>1:
   for key,h in m.items():
    if h not in imgs: imgs[h]=np.asarray(Image.open(b/g/key/f))
  for l,r in itertools.combinations(m,2):
   a,z=m[l],m[r]
   if a==z: stats=(0,0,0,0,'','','','','','')
   else:
    if (a,z) not in lookup:
     u,v=imgs[a],imgs[z]
     y,x=np.nonzero(np.any(u!=v,axis=2))
     dif=np.abs(u[y,x].astype(np.int16)-v[y,x])
     i,c=np.unravel_index(dif.argmax(),dif.shape)
     lookup[a,z]=(len(x),(dif.max(axis=1)>1).sum(),(dif.max(axis=1)>8).sum(),dif.max(),x[i],y[i],'RGBA'[c],tuple(map(int,u[y[i],x[i]])),tuple(map(int,v[y[i],x[i]])),(int(x.min()),int(y.min()),int(x.max()),int(y.max())))
    stats=lookup[a,z]
   pairs.append([g,f,l,r,*stats])
 write('pairs.csv','group file left right different gt1 gt8 max x y channel leftRGBA rightRGBA bbox',pairs)
if __name__=='__main__': main()
