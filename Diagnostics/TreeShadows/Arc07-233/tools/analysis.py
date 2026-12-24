from pathlib import Path
import csv, json, math, hashlib, shutil, sys
import numpy as np
from PIL import Image
D=Path(__file__).resolve().parents[1];Q=D/'shots'; C=D/'checks'; OUT=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-TreeShadows-234')
cam=['nora','park','near','handover']; modes=['Dev-day','A1-day','Dev-dusk','A1-dusk']
mac=['Dev-day-m2','A1-day-m2r','Dev-dusk-m2','A1-dusk-m2']
base=[m+'-b2' for m in modes];phone=[m+'-p3' for m in modes]
pts=np.loadtxt('/Volumes/SkyArcStorage/SideChat/2026-12-22-AQ1/公园投影.csv',delimiter=',',skiprows=1,usecols=(1,2,3,4))
assert pts.shape==(236,4)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
 with p.open() as f:return list(csv.DictReader(f))
def save(path,table):
 with path.open('w',newline='') as f:
  c=csv.DictWriter(f,fieldnames=list(table[0]));c.writeheader();c.writerows(table)
def proj(r,sun,d=1):
 v=np.array([int(k,16) for k in r['vp'].split('-')],dtype=np.uint32).view('float32').astype('float64').reshape((4,4),order='F')
 origin=np.array([float(r[k]) for k in 'xyz'])
 xyz=pts[:,:3]-origin-np.array([sun[0],0,sun[2]])/sun[1]*pts[:,3:4]*.62*d
 clip=np.column_stack((xyz,np.ones(len(pts))))@v.T
 pix=(clip[:,:2]/clip[:,3:]*[.5,-.5]+.5)*[1536,1081]
 xy=np.floor(pix).astype(int)
 return xy[(clip[:,3]>0)&np.all((xy>=3)&(xy<[1533,1078]),axis=1)]
def stats(a):
 if not len(a) or not np.isfinite(a).all() or min(a)<=0: return [None]*4
 return [round(float(x),5) for x in [np.median(a),np.percentile(a,95),np.mean(a),max(a)]]
def metric(a,b):
 dif=a[:,:,:3]-b[:,:,:3]
 mx=np.abs(dif).max(2)
 return dict(changed=int(np.sum(mx>0)),pct=round(100*np.mean(mx>0),4),ge8=int(np.sum(mx>=8)),ge32=int(np.sum(mx>=32)),peak=int(mx.max()),meanAbs=round(float(np.abs(dif).mean()),4),darker8=int(np.sum(dif.sum(2)>=24)),brighter8=int(np.sum(dif.sum(2)<=-24)),alpha=int(np.sum(a[:,:,3]!=b[:,:,3])))
def fall(diff,xy):
 return sum(int(diff[y-3:y+4,x-3:x+4].max()>=24) for x,y in xy)
def rgb(p):
 with Image.open(p) as im:
  assert im.mode=='RGBA' and im.size==(1536,1081)
  return np.asarray(im,dtype=np.int16)
def analyze(mobile=False):
 ids={}; photo={}; photos=[]; ref=[]; timings=[]; tracks=[]; diffs=[]; park=[]; pairs=[]; frames={}; rets=[]
 for prefix,seq,platform in [(20,mac,'Mac'),(40,base,'Mac-old')]+([(0,phone,'Duo')] if mobile else []):
  for i,tag in enumerate(seq):
   folder=Q/tag;complete=(folder/'complete.txt').read_text()
   assert tag.startswith(modes[i]) and complete.startswith(tag+' Arc07 1536x1081 flight=61 photos=4') and 'streaming=false' in complete
   if i%2:
    assert f'rt_library={2+i//2}' in complete and 'quality=1' in complete
   else:assert 'wgsl_software_queries=true' in complete
   if prefix:
    receipt=json.loads((D/'logs'/(tag+'.json')).read_text())
    assert receipt['exit']==0 and receipt['overlap']==[]
   else:
    n=[1,4,2,3][i]
    receipt=json.loads((D/'duo'/f'export-{n}').read_text())
    assert receipt['label']==tag and all(sha(folder/f)==val for f,val in receipt['files'].items())
   poses=rows(folder/'photos.csv'); assert len(poses)==4
   for j,r in enumerate(poses):
    k=prefix+1+i+j*4;assert r['id']==f'{k:02d}' and r['view']==cam[j]
    photo[k]=r;ids[k]=folder/f"{k:02}-{cam[j]}.png"
    cmp={f:v for f,v in r.items() if f!='id'}
    if len(ref)<=j:ref.append(cmp)
    assert cmp==ref[j],(k,cmp,ref[j])
   if prefix==20:
    k=61+i;ids[k]=folder/f'{k}-return.png'
    assert sha(ids[k])==sha(ids[25+i])
    rets.append(dict(photo=25+i,returned=k,sha256=sha(ids[k])))
   flight=rows(folder/'flight.csv');assert len(flight)==61
   arr=[{k:r[k] for k in ['frame','time_s','x','y','z','eye_x','eye_y','eye_z']} for r in flight]
   assert all(int(row['library'])==(2+i//2 if i%2 else 0) for row in flight)
   if tracks:assert arr==tracks,(tag,next((a,b) for a,b in zip(tracks,arr) if a!=b))
   else:tracks=arr
   frames[tag]=flight
   rec=dict(platform=platform,variant=modes[i].split('-')[0],period=modes[i].split('-')[1],tag=tag,n=len(flight),thermal=','.join(sorted(set(r['thermal'] for r in flight))),streaming=sum(int(r['streaming']) for r in flight),library=flight[0]['library'])
   for kind in ['gpu','wall']:
    data=[float(a[kind+'_ms']) for a in flight]
    rec.update({kind+'_'+col:val for col,val in zip(['p50','p95','mean','max'],stats(data))})
   timings.append(rec)
   print(tag,rec['thermal'],rec['streaming'],rec['gpu_p50'],rec['gpu_p95'],rec['wall_p50'])
 for k,file in sorted(ids.items()):
  t=(k-1)%20%4
  photos.append(dict(id=f'{k:02d}',device='Duo' if k<=16 else 'Mac',state='return' if k>60 else ('before' if k>40 else 'after'),variant='A1' if t%2 else 'Dev',period='day' if t<2 else 'dusk',name=file.name,tag=file.parent.name,sha256=sha(file),**({a:b for a,b in photo[k if k<=60 else (25+t)].items() if a!='id'})))
 for k in range(21,37):
  a,b=rgb(ids[k+20]),rgb(ids[k]); m=metric(a,b); diffs.append(dict(a=k+20,b=k,**m))
  i=(k-21)%4;sun=[.63,.92,.42] if i<2 else [-.46,.162,-1.]
  d=(a[:,:,:3]-b[:,:,:3]).sum(2)
  xy=proj(photo[k],sun);opp=proj(photo[k],sun,-1)
  park.append(dict(photo=k,original=k+20,candidates=len(xy),dark=fall(d,xy),control=len(opp),controlDark=fall(d,opp)))
  print(k,'change',m['changed'],'darker',m['darker8'],'brighter',m['brighter8'],'probes',fall(d,xy),'of',len(xy), 'reverse',fall(d,opp),'of',len(opp))
 for k in list(range(21,37,2))+(list(range(1,17,2)) if mobile else []):
  a,b=rgb(ids[k]),rgb(ids[k+1]);m=metric(a,b)
  pairs.append(dict(dev=f'{k:02}',a1=f'{k+1:02}',**m))
  if k<20:print(k,k+1,m)
 for tab,body in [('photos',photos),('timing',timings),('changes',diffs),('park',park),('paired',pairs),('return',rets)]:
  save(C/((('all-' if mobile else 'mac-')+tab)+'.csv'),body)
 if mobile:
  (OUT/'photos').mkdir(exist_ok=True);(OUT/'records').mkdir(exist_ok=True)
  for f in ids.values():
   dest=OUT/'photos'/f.name
   if not dest.exists():shutil.copyfile(f,dest)
   assert sha(dest)==sha(f)
  for f in C.glob('all-*.csv'):shutil.copyfile(f,OUT/'records'/f.name[4:])
  for tag in frames:
   for name in ['flight.csv','photos.csv','complete.txt']:
    shutil.copyfile(Q/tag/name, OUT/'records'/(tag+'-'+name))
  (C/'report_data.json').write_text(json.dumps(dict(photos=photos,timing=timings,changes=diffs,park=park,paired=pairs,returns=rets,frames={k:v for k,v in frames.items() if k in phone})))
if __name__=='__main__':analyze('--mobile' in sys.argv)
