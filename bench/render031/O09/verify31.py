"""Check saved readbacks and localize same-world drift before and after edge grading.
Hash on stream includes buffer addresses, so a changed hash is not proof of changed tiles."""
from pathlib import Path
import os, sys, re
sys.path.insert(0,os.environ['K'])
from data31 import *
import numpy as np
root=D/'jobs/O09'
def picture(path,w,h):
 assert path.stat().st_size==w*h*4,path
 return np.memmap(path,dtype=np.uint8,mode='r',shape=(h,w,4))
def diff(a,b):
 assert a.shape==b.shape
 # No resampling. Row strips avoid storing 2 new full-size textures.
 ys=[];xs=[];peaks=[];pixels=[];energy=0
 for i in range(0,a.shape[0],256):
  u,v=a[i:i+256],b[i:i+256]
  z=np.abs(u.astype(np.int16)-v)
  assert np.max(z[:,:,3])==0
  h=z.max(2);y,x=np.nonzero(h)
  ys.extend(y+i);xs.extend(x);peaks.extend(h[y,x]);energy+=int(np.sum(np.square(z,dtype=np.int32)))
  for yy,xx in zip(y,x):
   pixels.append((yy+i,xx,tuple(map(int,u[yy,xx,:3])),tuple(map(int,v[yy,xx,:3]))))
 sq=energy/(a.shape[0]*a.shape[1]*3)
 return set(zip(ys,xs)),dict(n=len(xs),peak=int(max(peaks,default=0)),gt2=sum(int(v)>2 for v in peaks),gt8=sum(int(v)>8 for v in peaks),psnr=round(10*math.log10(255*255/sq),5)if sq else 'inf',bbox=';'.join(map(str,(min(xs),min(ys),max(xs),max(ys))))if xs else'-'),pixels
def near(z,src,n):
 return sum(any((y+a,x+b) in src for a in range(-n,n+1)for b in range(-n,n+1))for y,x in z)
def verify(p):
 s=p.name
 print(s,flush=True)
 ev=read(p/'evidence.csv');ep=read(p/'evdiff.csv');raw=read(p/'pairs.csv')
 assert ev and [int(x['draw'])for x in ev]==list(range(len(ev)))
 assert all(x['color_reread']==x['mirror_reread']=='true'for x in ev)
 assert all(x['reread_ok']=='true' for x in ep)
 by={(x['check'],x['shot']):x for x in raw if x['expect']=='equal'}
 assert len(by)==len(ep),(len(by),len(ep))
 data=[];points=[]
 h,w=2007,2853
 assert read(p/'dims.csv')[0]==dict(kind='color',w=str(w),h=str(h))
 tag=0
 for x in ep:
  check,shot=x['check'],x['shot'];other=by[(check,shot)]
  assert all(x[z]==other[z] for z in ['diff_px','pass'])
  a,b=ev[int(x['a_draw'])],ev[int(x['b_draw'])]
  assert x['a_ctx']==a['ctx']and x['b_ctx']==b['ctx']
  cmp=re.match(r'arm(\d+)-(solo|same|towers)-(\d+)',check)
  row=dict(run=s,ctx=cmp[2]if cmp else 'repeat'if re.search(r'\d{3}$',check)else 'control',
           cycle=int(cmp[3]) if cmp else '',position=int(cmp[1]) if cmp else '',
           same_heat=int(x['thermal_a']==x['thermal_b']),streams_equal=int(x['stream']=='='),
           depth_read=int(a['depth']!='0000000000000000'and b['depth']!='0000000000000000'),**x)
  assert (a['color']==b['color'])==(x['diff_px']=='0')
  assert (a['mirror']==b['mirror'])==(other['mirror_px']=='0')
  for src in ('image','cloud','shadow','foliage','district','depth','landing','stream','leaves','rt'):
   assert (a[src]==b[src])==(x[src]=='=')
  if x['pass']=='false':
   pre=p/f'mismatch-{tag:03d}';tag+=1
   def elem(suffix):return pre.with_name(pre.name+'-'+suffix)
   ca=elem('A.bgra');cb=elem('B.bgra')
   loc,t,rgb=diff(picture(ca,w,h),picture(cb,w,h))
   assert t['n']==int(x['diff_px'])and t['bbox']==other['bbox'],(pre,t,other)
   row.update(**t,tag=pre.name,shaA=digest(ca),shaB=digest(cb))
   ma=elem('A-mirror.bgra');mb=elem('B-mirror.bgra')
   assert (ma.exists()and mb.exists()and digest(ma)==digest(mb)) if a['planar']=='true' else a['mirror']==b['mirror']=='-'
   for y,j,u,v in rgb:
    points.append(dict(run=s,tag=pre.name,check=check,shot=shot,stage='out',x=int(j),y=int(y),A=' '.join(map(str,u)),B=' '.join(map(str,v))))
   if elem('B-image.raw').exists():
    def stagepath(role,stage):
     file=elem(f'{role}-{stage}.raw')
     if not file.exists() and role=='A' and a['ctx']=='A-base':
      file=p/'deep'/f"A-base-{int(a['shot']):02d}-{stage}.raw"
     return file
    pa,pb=stagepath('A','image'),stagepath('B','image')
    if pa.exists():
     idx,m,rgb=diff(picture(pa,w,h),picture(pb,w,h))
     assert bool(m['n'])==(x['image']=='x')
     row.update(**{'image_'+k:v for k,v in m.items()},out_near1=near(loc,idx,1),out_near3=near(loc,idx,3),image_shaA=digest(pa),image_shaB=digest(pb))
     for y,j,u,v in rgb:
      points.append(dict(run=s,tag=pre.name,check=check,shot=shot,stage='image',x=int(j),y=int(y),A=' '.join(map(str,u)),B=' '.join(map(str,v))))
     for key in ('cloud','shadow','landing','foliage','district','depth'):
      la,lb=stagepath('A',key),stagepath('B',key)
      if la.exists() and lb.exists():assert (digest(la)==digest(lb))==(x[key]=='=')
  data.append(row)
 assert len(list(p.glob('mismatch-*-A.bgra')))==tag
 arms=read(p/'arms.csv')
 for a in arms:
  assert a['a_stamp']==a['a_stamp_after'] and a['shared_rt']=='0'
  f=[r for r in data if r['position']==int(a['arm'])]
  assert len(f)==int(a['cycles'])and sum(x['pass']=='false'for x in f)==int(a['failures'])
 print('  same checks',len(data),'failed',tag,'mismatched color points',sum(int(x['diff_px'])for x in data),'peak',max(x.get('peak',0)for x in data))
 return data,points
def main():
 data=[];pixels=[]
 for p in sorted((root/'out').glob('*/evdiff.csv')):
  if not(p.parent/'failures.txt').exists():continue
  checks,points=verify(p.parent)
  data.extend(checks);pixels.extend(points)
 report=[]
 for k in sorted(set((e['run'],e['ctx'])for e in data)):
  a=[e for e in data if (e['run'],e['ctx'])==k]
  spans=[e for e in a if e['pass']=='false']
  report.append(dict(run=k[0],arm=k[1],total=len(a),failed=len(spans),changed_pre_grade=sum(x['image']=='x'for x in a),
    total_pixels=sum(int(e['diff_px'])for e in spans),peak=max((e.get('peak',0)for e in spans),default=0),
    changed_depth=sum(x['depth']=='x' for x in a if x['depth_read']),checked_depth=sum(x['depth_read']for x in a),
    same_stream_handle=sum(x['streams_equal']for x in a),same_stream_diff=sum(x['streams_equal']for x in spans),
    same_uniform_tail_diff=sum(x['uni_tail']=='='for x in spans),near3=sum(x.get('out_near3',0)for x in spans),
    deep_points=sum(int(x['diff_px'])for x in spans if 'image_n'in x)))
 save('09-redraw.csv',data);save('09-redraw-arms.csv',report)
 if pixels:save('09-redraw-pixels.csv',pixels)
if __name__=='__main__':main()
