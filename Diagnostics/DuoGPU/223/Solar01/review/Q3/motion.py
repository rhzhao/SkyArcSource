from audit import *
from itertools import groupby
from operator import itemgetter
pairs=list(csv.DictReader(open('pairs.csv')))
def key(r):return tuple(r[k] for k in rows[0] if k!='number')
group=collections.defaultdict(list)
for r in pairs:group[key(r)].append(r)
for rs in group.values():
 for s in 'ab':assert len(set(r[s+'_rgba_sha256'] for r in rs))==1
 for r in rs:r['same_capture_params']=' '.join(i['number'] for i in rs if i!=r)
tracks=collections.defaultdict(list)
for rs in group.values():
 r=rs[-1]; tracks[tuple(r[k] for k in ('sequence','id','period','scene','quality','w','h','out_w','out_h','rt','weather'))].append(r)
clips=[];unique={}; coverage={}
for a in tracks.values():
 a.sort(key=lambda r:float(r['t']))
 for i,r in enumerate(a):
  if i and abs(float(r['t'])-float(a[i-1]['t'])-1/30)<1e-5:clips[-1].append(r)
  else:clips.append([r])
clips=sorted([a for a in clips if len(a)>1],key=lambda a:int(a[0]['number']))
lines=[]
for a in clips:
 data=[];prev=None
 for r in a:
  n=r['number'];assert not int(r['px'])
  im,_=load(n,'a')
  y=np.asarray(Image.fromarray(im).convert('L'))
  # disjoint blocks covering entire frame
  blocks=np.add.reduceat(np.add.reduceat(y,np.arange(0,2007,96),axis=0),np.arange(0,2853,96),axis=1)/np.outer(np.diff(np.r_[0:2007:96,2007]),np.diff(np.r_[0:2853:96,2853]))
  reds=((im[:680,:,0]>160)&(im[:680,:,1]<80)&(im[:680,:,2]<80))
  out=dict(number=n,sequence=r['sequence'],scene=r['scene'],t=r['t'],alias=r['same_capture_params'],Ymean=y.mean(),upper_red=int(reds.sum()),prev='',dt='',dx='',dy='',dz='',distance='',dY='',L_MAD='',L_changed='',L_gt32='',tile_residual='',tile_xy='',residual_gt8='',prev_equal='')
  if prev is not None:
   v,p,yp=prev
   d=y.astype('i2')-yp
   step=[float(r[k])-float(v[k]) for k in 'xyz']
   out.update(prev=v['number'],dt=round(float(r['t'])-float(v['t']),5),dx=step[0],dy=step[1],dz=step[2],distance=np.linalg.norm(step),dY=d.mean(),L_MAD=abs(d).mean(),L_changed=np.count_nonzero(d),L_gt32=np.count_nonzero(abs(d)>32),prev_equal=v['a_rgba_sha256']==r['a_rgba_sha256'])
  prev=r,blocks,y
  data.append((out,blocks))
  coverage[key(r)]=n
 for i,(out,block) in enumerate(data):
  if 0<i<len(data)-1:
   residual=block-0.5*(data[i-1][1]+data[i+1][1])
   row,col=np.unravel_index(abs(residual).argmax(),residual.shape)
   out.update(tile_residual=residual[row,col],tile_xy=f'{col*96} {row*96}',residual_gt8=int((abs(residual)>8).sum()))
  lines.append({k:round(v,7) if isinstance(v,float) else v for k,v in out.items()})
 print(a[0]['sequence'],a[0]['number'],a[-1]['number'],[(x['number'],round(x['L_MAD'] or 0,2),round(x['dY'] or 0,3),x['upper_red'],round(x['tile_residual'] or 0,1),x['tile_xy']) for x,b in data])
save('motion.csv',lines)
for r in pairs:
 r['sample_id']=coverage.get(key(r),'')
 r['sampling']='序列取样' if r['sample_id']==r['number'] else ('同刻复拍' if r['sample_id'] else '单点或稀疏')
 r['comparison']='一致' if not int(r['px']) else '存在差异'
save('records.csv',pairs)
