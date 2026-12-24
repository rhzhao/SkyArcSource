import os,csv,json,filecmp,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageChops
base=Path('/Volumes/SkyArcStorage/Diagnostics')
M=base/'Metal217/duo-now'
P=base/'Sprint217/phone217'
J=Path(__file__).resolve().parent
def rows(d,n='flight'):
 with open(d/(n+'.csv')) as f:return list(csv.DictReader(f))
def group(g):
 prefix,pattern={'day':('sun01','photos-217-*-142724-*'),'dusk':('dusk01','photos-217-*-142512-*'),'ND':('testD1','nora-photos-217-*-133318-*'),'NS':('testS1','nora-photos-217-*-133436-*')}[g]
 old,=P.glob(pattern)
 return [old/'data']+[M/'runs'/(prefix+str(i))/'data' for i in [1,2,3]]
def readcheck(g):
 ds=group(g)
 keys='id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h mist_test full_mirror weather'.split()
 keysn='serial id t cx cy cz agl gear shot aircraft throttle'.split()
 for ix,d in enumerate(ds):
  f=rows(d); ref=rows(ds[0])
  def diff(a,b,ks):return {k for x,y in zip(a,b) for k in ks if x[k]!=y[k]}
  print(g,ix,len(f),diff(f,ref,keys),{k:sorted({x[k] for x in f}) for k in 'thermal low_power streaming skips status interrupted period weather quality rt fx w h out_w out_h'.split()})
  if g.startswith('N'):
   n=rows(d,'nora');print('nora',len(n),diff(n,rows(ds[0],'nora'),keysn),set(x['aircraft'] for x in n),[(x['serial'],x['t'],x['planar']) for x in n if x['shot']=='1' or x['serial']=='618'])
  if ix:
   rt=rows(d,'route218');print('route',len(rt),set(x['arm'] for x in rt),sum(int(x['hidden_sea']) for x in rt),[(x['serial'],x['planar'],x['hidden_sea']) for j,x in enumerate(rt) if j==0 or rt[j-1]['planar']!=x['planar'] or rt[j-1]['hidden_sea']!=x['hidden_sea']])
   print('distinct PNG vs first A', [p.stem for p in sorted(ds[1].glob('*.png')) if not filecmp.cmp(p,(d if ix!=1 else ds[0])/p.name,shallow=False)],flush=True)
def view(g,ids,which=1,w=760):
 ds=group(g); h=round(w*2007/2853)
 out=Image.new('RGB',(2*w,((len(ids)+1)//2)*(h+20)))
 pen=ImageDraw.Draw(out)
 for j,i in enumerate(ids):
  d=ds[which]; s='%02d'%i; x=j%2*w;y=j//2*(h+20)
  im=Image.open(d/(s+'.png'));im.thumbnail((w,h),Image.Resampling.BILINEAR)
  pen.text((x+5,y+2),f'{s} / {d.parent.name}',fill='white',font_size=15);out.paste(im,(x,y+20))
 out.save(J/(g+'-%02d-%02d-%d.jpg'%(ids[0],ids[-1],which)),quality=93)
if __name__=='__main__':
 for g,l,r in [('day',1,14),('dusk',15,28),('ND',1,4),('NS',1,4)]:
  readcheck(g)
  for i in range(l,r+1,4):view(g,list(range(i,min(i+4,r+1))))
  if g[0]=='N':view(g,[1,2,3,4],2)
