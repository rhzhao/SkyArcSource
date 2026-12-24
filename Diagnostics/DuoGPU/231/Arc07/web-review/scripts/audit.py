"""Read-only PNG/raw verification. Outputs tables; no images modified or generated."""
from pathlib import Path
import json,csv,hashlib,re,collections,functools,os,sys
from PIL import Image
import numpy as np
Q=Path(__file__).resolve().parents[1];D=Q.parent;T=Q/'stage';E=T/'evidence';A=Q/'qa'
def read(p):
 with open(p,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write(p,rows):
 with open(p,'w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def dump(p,d):
 p.write_text(json.dumps(d,ensure_ascii=False,separators=(',',':')))
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(Path(p).read_bytes())
def rgba(p):
 with Image.open(p) as im:
  assert im.mode=='RGBA'and im.format=='PNG' and not im.is_animated,(p,im.mode)
  x=np.asarray(im)
  assert x.shape[-1]==4
  return x
@functools.lru_cache(maxsize=None)
def att(p):
 if not p.is_file():return []
 return read(p)
def timeplace(path,s):
 if path.suffix=='.bgra':
  run=path.parent.parent if path.parent.name in ['main','planar'] else path.parent
  r=next(z for z in att(run/'observed.csv') if int(z['serial'])==s and int(z['rep'])==int(path.stem.split('-')[-1]))
  assert r['role']=='read',(s,run,r['role'])
  return float(r['t']),''
 if path.suffix=='.png':
  if 'b221' in str(path) and path.stem.isdigit():
   r=next(z for z in att(path.parent/'flight.csv') if int(z['id'])==s)
   return float(r['t']),r['scene']
  if path.name.startswith('Nora-'):
   return {211:5.0,325:8.8,490:14.3,565:16.8,610:18.3}[s],{211:'港铁',325:'绿穹顶',490:'湖心',565:'东岸越顶',610:'高楼越顶'}[s]
  if 'Solar01' in str(path):
   r=next(z for z in att(D.parents[1]/'223/Solar01/results/blind-key.csv') if str(path).endswith(z['left_file'])or str(path).endswith(z['right_file']))
   return float(r['t']),r['scene']
 return None,''
html=(Q/'prior/index.html').read_text()
orig=json.loads(re.search('<script id="data" type="application/json">(.*?)</script>',html,re.S)[1])['gallery']
plan=json.loads((A/'plan.json').read_text())
assert len(orig)==275 and len(plan)==128
index={(i['id'],i['side']):i for i in read(E/'display-files.csv')}
old=read(D/'maclab/private/order.csv')
added={(i['id'],i['side']):i for i in read(A/'added.csv')}
files=[];pairs=[];stats=[];seen={};unique={};densedir=A/'heavy';densedir.mkdir(exist_ok=True)
assert sorted(f.name for f in (T/'originals').glob('*.png'))==[f'{i:03d}-{s}.png' for i in range(1,404) for s in 'LR']
for k,a in enumerate(orig+plan,1):
 id=a['id'];assert id==f'{k:03d}'
 a.setdefault('layer','blind');entry=[];v={};tm=[];place=None;sn=a['serial']
 for side in 'LR':
  fn=f'{id}-{side}.png';p=T/'originals'/fn;s=digest(p)
  if k<=275:
   r=index[id,side]
   assert r['png']=='originals/'+fn and r['png_sha256']==s==a['sha'+side]
   if k<=270:
    assert old[k-1]['id']==id and int(old[k-1]['s'])==sn
    raw=Path(old[k-1][side])
   else:raw=Path(r['original'])
  else:
   r=added[id,side];assert r['png']==fn and r['sha256']==s
   raw=Path(r['source']);assert str(raw)==a[side]['path'] and r['source_sha256']==a[side]['sha']
  assert raw.resolve(strict=True)==raw and p.is_file() and not p.is_symlink()
  pixels=rgba(p);h,w,_=pixels.shape;sh=sha(pixels)
  if k<=275:assert sh==r['rgba_sha256'] and w==a['width'] and h==a['height']
  rbuf=raw.read_bytes();rs=sha(rbuf)
  if k>275: assert rs==r['source_sha256']
  if raw.suffix=='.bgra': assert np.array_equal(pixels,np.frombuffer(rbuf,np.uint8).reshape(h,w,4)[:,:,[2,1,0,3]]),(id,side,raw)
  elif raw.suffix=='.raw':assert sha(rbuf)==sh
  else:assert raw.suffix=='.png'and (s==rs or np.array_equal(pixels,rgba(raw))),str(raw)
  t,loc=timeplace(raw,sn);tm.append(t);place=place or loc
  entry.append(sh);v[side]=pixels
  unique.setdefault(sh,fn)
  files.append(dict(id=id,side=side,png='originals/'+fn,width=w,height=h,png_sha256=s,rgba_sha256=sh,source=a['source'],serial=sn,layer=a['layer'],original=str(raw),original_sha256=rs,first_matching_png=unique[sh]))
  a['sha'+side]=s
 assert tm[0]==tm[1],(k,tm)
 a['time']=tm[0]
 if place and 'Nora' not in a.get('place',''):a['place']=place
 a.setdefault('place','');a.setdefault('period','白天')
 assert v['L'].shape==v['R'].shape
 test=a.get('test','R')
 ref='R' if test=='L' else 'L'
 delta=v[test].astype(np.int16)-v[ref]
 absd=np.abs(delta);z=absd.max(2)
 y,x=np.where(z);count=len(y);npeak=int(z.max())
 assert not np.any(absd[:,:,3]),(id,'alpha changed')
 if k<=275:assert (count,npeak)==(a['count'],a['peak']),(id,count,npeak)
 if k>275 and a['expect']!=None:assert (count,npeak)==(a['expect'],a['peak']),(id,count,npeak,a['expect'],a['peak'])
 dense=count>10000
 if count:
  u=int(np.argmax(z[y,x]))
  bbox=[int(x.min()),int(y.min()),int(x.max()),int(y.max())]
  # Largest count of changes in any 32x32 patch, including windows that overlap tile boundaries.
  ii=np.zeros((h+1,w+1),dtype=np.int32);ii[1:,1:]=(z>0).cumsum(axis=0,dtype=np.int32).cumsum(axis=1,dtype=np.int32)
  box=ii[32:,32:]-ii[:-32,32:]-ii[32:,:-32]+ii[:-32,:-32];by,bx=np.unravel_index(box.argmax(),box.shape)
  nbx=min(w-1,int(bx+16));nby=min(h-1,int(by+16));bnum=int(box[by,bx]);del ii,box
  t0=np.where((x>=bx)&(y>=by)&(x<bx+32)&(y<by+32))[0]
  dens=int(t0[np.argmin((x[t0]-nbx)**2+(y[t0]-nby)**2)])
  if dense:
   # Keep peak, dense point and up to 1024 samples, evenly spaced by raster order. Store every point in full data.
   sample=np.unique(np.r_[np.linspace(0,count-1,1024,dtype=int),u,dens])
   name='probe-'+id+'-all.npz'
   np.savez_compressed(densedir/name,x=x.astype(np.uint16),y=y.astype(np.uint16),L=v['L'][y,x],R=v['R'][y,x])
   u=int(np.where(sample==u)[0][0]);dens=int(np.where(sample==dens)[0][0])
   x,y=x[sample],y[sample]
  pts=np.c_[x,y,delta[y,x]].astype(int).tolist()
  rgb=[o for o in np.c_[v['L'][y,x,:3],v['R'][y,x,:3]].astype(np.uint8).reshape(-1,6).tolist()]
  if k<=275:assert sorted(pts)==sorted(a['points']),(k,pts[:2],a['points'][:2])
  if k<=275:
   oldpts=a['points']
   pos={(p[0],p[1]):(v,i) for i,(p,v) in enumerate(zip(pts,rgb))}
   u,dens=oldpts.index(pts[u]),oldpts.index(pts[dens]);pts=oldpts;rgb=[pos[p[0],p[1]][0] for p in pts]
  assert max(abs(t)for t in pts[u][2:])==npeak
 else:pts=[];rgb=[];u=dens=bnum=0;bbox=[]
 dup=seen.setdefault(tuple(sorted(entry)),id)
 a.update(test=test,width=w,height=h,count=count,peak=npeak,points=pts,rgb=rgb,peakIndex=u,denseIndex=dens,denseCount=bnum,first=dup,dense=dense,at8=int((z>=8).sum()),at32=int((z>=32).sum()),at64=int((z>=64).sum()),single=int((z==1).sum()),bbox=bbox)
 a.pop('L',None);a.pop('R',None)
 a['uidL'],a['uidR']=[unique[k0] for k0 in entry]
 pairs.append(a)
 stats.append(dict(id=id,source=a['source'],serial=sn,period=a['period'],time=tm[0],layer=a['layer'],width=w,height=h,changed=count,ratio_percent='%.9f'%(100*count/(w*h)),peak=npeak,peak_x=pts[u][0] if pts else '',peak_y=pts[u][1] if pts else '',delta_eq1=a['single'],delta_ge8=a['at8'],delta_ge32=a['at32'],delta_ge64=a['at64'],max_count_in_32x32=bnum,first_equivalent_pair=dup,sign=test+'-'+ref,points_listed_in_ui=len(pts)))
 if k%40==0:print('verified',k,flush=True)
assert len(pairs)==403 and len(files)==806
write(E/'all-photos.csv',files);write(E/'photo-differences.csv',stats)
dump(A/'gallery.json',pairs);dump(A/'unique.json',list(unique.values()))
print('Unique images',len(unique),'unordered pairs',len(seen),'changed',sum(bool(i['count'])for i in pairs),'different dedup',sum(bool(i['count']) and i['id']==i['first'] for i in pairs))
# X1 diagnostic. This is a map of real branch records, not a rendered frame.
folder=D/'maclab/x1r2-01'
def words(name):return np.fromfile(folder/name,'<u4').reshape(96,128,4)
x0=words('direct0.detail.raw');x1=words('bc3.detail.raw');live=words('direct0.record.raw')[:,:,0]!=0
m=x0[:,:,2]!=x1[:,:,2]
assert live.sum()==9781 and m.sum()==1287 and np.all(live[m]) and np.array_equal(x0[:,:,1],x1[:,:,1])
masks=np.where(m,2,np.where(live,1,0))
xrows=[]
for y,x in zip(*np.where(m)):
 l,r=x0[y,x],x1[y,x]
 xrows.append(dict(x=int(x+704),y=int(y+640),hw=float(l[0].view('<f4')),reconstructed=float(r[0].view('<f4')),rounded=int(l[1]),before=int(l[2].view('<i4')),after=int(r[2].view('<i4'))))
write(E/'x1-branch-locations.csv',xrows)
dump(A/'x1.json',{'cells':''.join(map(str,masks.flatten().tolist())),'example':next(o for o in xrows if o['x']==748 and o['y']==642),'files':{p.name:digest(p)for p in [folder/(u+'.raw') for u in ['direct0.detail','direct0.record','bc3.detail']]}})

