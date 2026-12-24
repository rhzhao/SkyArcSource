"""Offline-only winner classification, for main-view part 7 pixels.
Do not use the instrumented colors or durations as release evidence.
"""
from pathlib import Path
import sys,hashlib,json,csv
from run import D,ROOT,digest
assert D==ROOT/'stock'
base=D/'proof/M03stable'
key='MixHits'
dest=D/'proof'/key
# Exact extremes survive BGRA8 sRGB. Use two complementary palettes to
# reject natural colors and foreground overlays, and report excluded pixels.
names=('sky_no_query','miss','aircraft','building','terrain')
colors=((255,0,255),(255,255,0),(255,0,0),(0,255,0),(0,255,255))
def edit(s,inverse=False):
 def color(k):
  return 'metal::float3('+','.join(str(int(bool(i)^inverse))+'.0f' for i in colors[k])+')'
 def load(a):
  assert s.count(a+'(')==1
  i=s.index(a+'(')
  return s[i:s.index('\n}',i)+2]
 def one(fn,a,b):
  assert fn.count(a)==1,a
  return fn.replace(a,b)
 ray=load('Bounce scene_ray')
 water=load('metal::float3 water_radiance')
 old=ray
 ray=one(ray,'Bounce scene_ray(', 'Bounce diagLakeHit217(')
 ray=one(ray,'Bounce hit_3 = Bounce {12600.0, {}, metal::float3(0.0), 0.0};','Bounce hit_3 = Bounce {12600.0, {}, '+color(1)+', 0.0};')
 for mark,idx in [('hit_3 = _e25;',2),('hit_3 = Bounce {_e43.d, {}, _e47, 1.0 - metal::smoothstep(0.8 * reach_5, reach_5, _e43.d)};',3),('hit_3 = _e89;',4)]:
  extra='hit_3.rgb = '+color(idx)+';'
  if idx==2:extra='if (_e25.d < _e24.d) { '+extra+' } else { hit_3.rgb = '+color(1)+'; }'
  ray=one(ray,mark,mark+' '+extra)
 assert old.count('reliefHit(')==ray.count('reliefHit(')==1 and old.count('city_ray(')==ray.count('city_ray(')==1
 fn=one(water,'metal::float3 water_radiance(', 'metal::float3 diagLakeColor217(')
 fn=one(fn,'return _e9;','return '+color(0)+';')
 fn=one(fn,'Bounce _e38 = scene_ray(', 'Bounce _e38 = diagLakeHit217(')
 fn=one(fn,'return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0 - metal::smoothstep(2350.0, 3900.0, dist_4)));','return _e38.rgb;')
 s=one(s,water,water+'\n\n'+ray+'\n\n'+fn)
 call=next(l for l in s.splitlines() if ' = water_radiance(p_77, mirror_ray, dist_16, ' in l)
 assert '_e657 =' in call
 return one(s,call,'        if (g.origin.w == 0.0f) { return metal::float4('+call.split(' = ')[1][:-1].replace('water_radiance','diagLakeColor217')+', 1.0f); }\n'+call)
def make():
 assert digest(base/'SHA256SUMS')=='f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df'
 for reverse in [False,True]:
  out=dest.with_name(key+('R' if reverse else ''))
  src={}
  for row in (base/'SHA256SUMS').read_text().splitlines():
   h,n=row.split()
   assert digest(base/n)==h
   s=(base/n).read_text()
   src[n]=s if n in ('apple.metal','post.metal') else edit(s,reverse)
  assert len(src)==7
  out.mkdir()
  for n,s in src.items():(out/n).write_text(s)
  (out/'diagnostic.json').write_text(json.dumps(dict(release=False,classificationOnly=True,script=digest(Path(__file__)),complement=reverse,sources={n:digest(base/n) for n in src}),indent=2))
def count():
 import numpy as np
 from PIL import Image
 results=[]
 for period in (1,0):
  paths=[D/'nora'/f'{k}-{period}-1-photo-hits' for k in [key,key+'R']]
  record=[]
  for p in paths:
   assert (p/'ok').is_file()
   r=json.loads((p/'run.json').read_text()); assert r['aircraft']=='Arc07' and all(digest(D/'proof'/p.name.split('-')[0]/n)==h for n,h in r['libs'].items())
   frames=list(csv.DictReader((p/'raw.csv').open()))
   assert [int(f['frame']) for f in frames]==list(range(-60,630))
   record.append((r['exe'],r['route'],[tuple(f[k] for k in 'frame x y z cx cy cz speed agl bank gear period lib quality proof skip planar'.split()) for f in frames]))
  assert record[0]==record[1]
  for num in range(1,5):
   images=[np.asarray(Image.open(p/f'{num:02d}.png').convert('RGB')) for p in paths]
   assert all(im.shape==(1081,1536,3) for im in images)
   def mask(im):
    return (im[:,:,0].astype('u4')*256+im[:,:,1])*256+im[:,:,2]
   a,b=map(mask,images)
   pair=(a+b)==0xffffff
   result=dict(period=period,id=f'{num:02d}',any_change=int((a!=b).sum()))
   for name,c in zip(names,colors):result[name]=int((pair & (a==int.from_bytes(bytes(c),'big'))).sum())
   result['labeled']=sum(result[k] for k in names)
   result['unclassified_change']=result['any_change']-result['labeled']
   result['queries']=result['labeled']-result[names[0]]
   results.append(result)
   print(period,num,*list(result.values())[2:])
 with (D/'hits217.csv').open('x') as f:
  w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
if __name__=='__main__':{'make':make,'count':count}[sys.argv[1]]()
