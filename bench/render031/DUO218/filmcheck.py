"""Local alignment of H264 *display* observations to committed scene numbers.
Not a screenshot equality test. Do not join this set with presentation benchmarks.
Align via the in-run colour capture and an independent sequence of 81 Mac poses.
Use multiple independent spatial stripes and declare partial or ambiguous coverage.
The display includes the HUD, whereas engine snapshots are before composition.
"""
from pathlib import Path
import json,os,sys,math,csv,hashlib,bisect,statistics as S
from collections import Counter
import numpy as np
from PIL import Image
from checks import table,sha
from metrics218 import save
from accept218 import receipt
P=Path(os.environ['U']);root=P/'screen';D=Path(os.environ['D'])
WH=(168,118)
def reduced(p):
 # Read only. Feature arrays never overwrite captures.
 with Image.open(p) as a:
  a.draft('L',WH)
  rev=a.width<a.height
  shape=WH[::-1]if rev else WH
  x=np.asarray(a.convert('L').resize(shape,Image.Resampling.BILINEAR),dtype=np.float32)
  return x
def orient(a,idx):return np.rot90(a,idx,axes=(-2,-1))
def regions():
 x,y=np.meshgrid(np.arange(WH[0]),np.arange(WH[1]))
 # Do not rely on aircraft, compass, buttons or top/bottom status regions.
 left=(x>=25)&(x<66)&(y>=23)&(y<=84)
 right=(x>=102)&(x<143)&(y>=23)&(y<=84)
 top=(x>=42)&(x<125)&(y>=12)&(y<40)
 bottom=(x>=40)&(x<128)&(y>83)&(y<106)
 return [left|right|top|bottom,left,right,top,bottom]
def descriptor(a,w):
 # Difference from local mean preserves outlines across device colour transforms.
 h=a[:,w].astype(np.float32)
 h-=h.mean(1,keepdims=True)
 n=np.linalg.norm(h,axis=1,keepdims=True)
 return h/np.maximum(n,1.e-6)
def dist(a,b,w):
 x=descriptor(a,w);y=descriptor(b,w)
 return np.maximum(0.,1.-np.einsum('ik,jk->ij',x,y,optimize=True))
def frames(d):
 m=json.loads((d/'run.json').read_text());r=json.loads((d/'complete.json').read_text())
 assert m['receipt']==receipt()['receipt'] and m['mode']=='nora-photos'and m['build']==218
 assert m['model']=='Arc07' and m['quality']==1 and m['weather']==0 and m['arm'] in ['A','SEA']
 assert r['clip']==sha(d/'flight.mp4')and r['hashes']['flight.mp4']==r['clip']
 for file,digest in r['hashes'].items():assert sha(d/file)==digest
 fi=table(d/'data/flight.csv');tr=table(d/'data/route218.csv');nt=table(d/'data/nora.csv')
 assert len(fi)==len(tr)==len(nt)==690
 assert [i-60 for i,x in enumerate(tr)if x['hidden_sea']=='1']==(list(range(557,630)) if m['arm']=='SEA' else [])
 assert all(int(row['planar'])+int(row['hidden_sea'])==1 and row['arm']==m['arm'] for row in tr)
 assert [i-60 for i,x in enumerate(nt)if x['shot']=='1']==[150,264,429,504]
 clock=[float(x['present_s']) for x in fi[60:]]
 assert all(0<x<y for x,y in zip(clock[338:],clock[339:]))
 native=table(d/'native/times.csv')
 assert len(native)==int((d/'native/ok').read_text()) and [int(n['serial']) for n in native]==list(range(1,len(native)+1))
 ts=[float(n['offset_s']) for n in native]
 assert ts[0]==0 and all(x<=y for x,y in zip(ts,ts[1:])) and len(ts)>20
 assert len(set((i['width'],i['height'])for i in native))==1
 video=np.stack([reduced(d/'native'/('%04d.png'%int(i['serial']))) for i in native])
 screenshots=np.stack([reduced(d/('data/0%d.png'%s)) for s in (3,4)])
 w=regions()[0]
 best=[]
 for k in (0,1,2,3):
  v=orient(video,k)
  if v.shape[1:]!=screenshots.shape[1:]:continue
  ds=dist(v,screenshots,w)
  best.append((float(ds.min(axis=0).max()),k))
 error,k=min(best);v=orient(video,k)
 print('record',d.name,len(native),round(ts[-1],3),'turn',k,'fit',round(error,4),flush=True)
 points=[];parts=[]
 for j,ref in enumerate((429,504)):
  matrix=np.asarray([dist(v,screenshots[j:j+1],g).ravel()for g in regions()])
  vals=matrix[0];ix=int(np.argmin(vals))
  obs=[x for x in range(len(vals))if abs(ts[x]-ts[ix])>.2]
  margin=float(min(vals[i]for i in obs)-vals[ix])
  cert=sum(abs(ts[int(np.argmin(x))]-ts[ix])<=.060 for x in matrix[1:])
  good=vals[ix]<.22 and margin>.009 and cert>=2
  print(' anchor',ref,ix+1,round(ts[ix],3),round(float(vals[ix]),4),round(margin,4),cert,good)
  parts.append(dict(clip=d.name,arm=m['arm'],period=m['period'],frame=ref,video_serial=ix+1,ts=ts[ix],present_s=clock[ref],correlation=1-float(vals[ix]),margin=margin,spatial_agreement=cert,accepted=int(good)))
  if good:points.append((ix,ref,clock[ref]-ts[ix]))
 return m,clock,ts,v,parts,points
def base(period):
 p=D/'nora'/('A-%s-1-photo-exit31P%sQ1R1C1ABBA1'%(period,period))
 assert (p/'ok').is_file() and not any(t['skip']=='1'for t in table(p/'raw.csv'))
 m=json.loads((p/'run.json').read_text())
 assert m['sea']=='0' and m['options']['DIAG_SETTLE']=='1'and m['options']['DIAG_SPATIAL']=='1'
 return np.stack([reduced(p/f'frame-{i:04d}.png')for i in range(549,630)])
def monotone(a):
 out=a.copy()
 while True:
  if all(x[1]<=y[1]for x,y in zip(out,out[1:])):break
  bad=next(i for i,(x,y)in enumerate(zip(out,out[1:]))if x[1]>y[1])
  del out[bad if out[bad][2]>out[bad+1][2]else bad+1]
 return out
def pair(d,templates):
 m,c,ts,vid,anchors,points=frames(d)
 period=m['period']
 if period not in templates:templates[period]=base(period)
 movie=templates[period];poses=np.arange(549,630)
 sc=np.asarray([dist(vid,movie,w) for w in regions()])
 rows=[];q=[]
 for i,t in enumerate(ts):
  j=int(sc[0,i].argmin());f=j+549
  z=float(sc[0,i,j])
  margin=float(min(sc[0,i,abs(poses-f)>=4])-z)
  agree=sum(abs(int(v[i].argmin())-j)<=1 for v in sc[1:])
  ok=z<.22 and margin>.003 and agree>=2 and (not points or i>points[-1][0])
  if ok:q.append((i,f,z))
  rows.append(dict(clip=d.name,p=period,arm=m['arm'],video_serial=i+1,offset=t,best_mac=f,spatial_agree=agree,correlation=1.-z,margin=margin,candidate=int(ok),valid=0))
 q=monotone(q)
 lag=[c[f]-ts[i]for i,f,z in q if 549<f<629]
 if len(lag)<12 or not points:
  print('insufficient pose evidence',d.name,len(lag),len(points));return anchors,rows,dict(clip=d.name,accepted=0)
 mid=S.median(lag)
 delta=[1000*abs(mid-value)for i,f,value in points]
 jitter=S.median(abs(x-mid)for x in lag)
 # Estimate offsets using interior frames. Avoid stretching a short video to cover missing poses.
 print(' offset residuals ms',list(map(lambda x:round(x,2),delta)),'MAD',round(jitter*1e3,2),flush=True)
 ready=max(delta)<110 and jitter<.035
 for i,f,z in q:
  g=ts[i]+mid
  y=bisect.bisect_right(c,g)
  h=min(range(max(0,y-1),min(len(c),y+1)),key=lambda u:abs(c[u]-g))
  err=abs(g-c[f])*1e3
  rows[i].update(estimated=h,abs_offset_ms=err,valid=int(ready and err<45 and abs(h-f)<=1))
 trusted=[(r['best_mac'],r['video_serial'])for r in rows if r['valid']]
 inside={i for i,j in trusted if i>=557}
 rec=dict(clip=d.name,arm=m['arm'],p=period,codec='h264',accepted=int(ready and len(inside)>0),n=len(ts),duration=ts[-1],
     marker_error_ms=max(delta),mad_ms=jitter*1000,samples=len(trusted),distinct_likely_poses=len(inside),s557_to559=sum(k in inside for k in range(557,560)),first=min(inside,default=None),last=max(inside,default=None),
     missing=' '.join(str(x)for x in sorted(set(range(557,630))-inside)),sha256=sha(d/'flight.mp4'))
 print(' accepted',d.name,rec['accepted'],len(inside),rec['first'],rec['last'],flush=True)
 return anchors,rows,rec
def main():
 assert __debug__
 templates={};parts=[];matches=[];allinfo=[]
 for key in sys.argv[1:]:
  assert key.isalnum()
  a,b,c=pair(root/key,templates)
  parts+=a;matches+=b;allinfo.append(c)
 save('film-anchors',parts);save('film-observations',matches);save('film-coverage',allinfo)
if __name__=='__main__':main()
