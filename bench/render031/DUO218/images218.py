"""Independent image accounting for Build 218 on Duo.
A proof sampled on another frame never counts as an image of a skipped mirror.
No device calls and no image creation. Read the signed build's experiment logs.
"""
from pathlib import Path
import itertools,os,json,sys,re,math
from collections import Counter,defaultdict
from metrics218 import save
from accept218 import receipt
from time218 import units
from sweep import seal,sha,P,table,oldphoto
sys.path.insert(0,os.environ['K'])
from pixel31 import compare
def load(path):return json.loads(path.read_text())
stamp='id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h mist_test full_mirror weather'.split()
trace='serial id t cx cy cz agl gear shot aircraft throttle'.split()
def vector(row,keys):return tuple(row[k]for k in keys)
def poses(path,seq,previous=False):
 rows=table(path/'flight.csv')
 tr=table(path/'nora.csv')if seq else [{} for _ in rows]
 lib=[{}for _ in rows] if previous else table(path/'route218.csv')
 assert len(rows)==len(tr)==len(lib)
 assert not seq or (len(rows)==690 and [i-60 for i,v in enumerate(tr)if v['shot']=='1']==[150,264,429,504])
 summary={};pose=[]
 for i,(r,t,dev) in enumerate(zip(rows,tr,lib)):
  assert all(r[k]=='0' for k in ('low_power','interrupted','full_mirror','mist_test','weather'))
  assert r['status']=='4' and r['rt']=='1'
  if seq:assert r['id']==t['id'] and r['t']==t['t']and int(t['serial'])==i+1 and t['aircraft']=='Arc07'and float(t['gear'])==0 and abs(float(r['t'])-(i-60)/30)<.00001
  if not previous:assert int(dev['serial'])==i+1
  pose.append(vector(r,stamp)+(vector(t,trace)if seq else ()))
  if seq and t['shot']=='0':continue
  key=r['id']
  assert key not in summary
  img=path/(key+'.png')
  assert img.is_file()
  with img.open('rb')as f:
   a=f.read(24)
  assert a[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(a[16:20],'big')==int(r['out_w']) and int.from_bytes(a[20:24],'big')==int(r['out_h'])
  summary[key]=dict(index=i,frame=i-60 if seq else i,position=r,extra=t,skip=int(dev['hidden_sea']) if dev else '',planar=int(dev['planar']) if dev else int(t['planar'])if t else '',lib=dev.get('library',''),file=img)
 assert sorted(summary)==sorted(x.stem for x in path.glob('*.png'))
 return pose,summary
def picture_sets():
 y=receipt()
 sources={};batches={};previous={};angles=[];v=[]
 for f in sorted((P/'batches').glob('*.ok.json')):
  tag=f.name.split('.')[0]
  u=units(tag)
  if u['cases'][0][1]not in ('photos','nora-photos'):continue
  for j,case in enumerate(u['cases']):
   label,mode,p,arm,q,shot=case
   path=P/'runs'/label;seq=mode=='nora-photos'
   stat=seal(*case)
   log=(path/'launch.log').read_text()
   assert 'SkyArc A1 Metal hardware RT' in log and 'Duo aircraft=Arc07'in log
   assert re.findall('Duo218 arm=(\\w+)',log)==[arm]
   assert u['receipt']==y['receipt'] and (arm=='A')==(u['order'][j]=='A')
   pose,shots=poses(path/'data',seq)
   sources[label]=pose,shots
   assert not any(k in log for k in ['panicked at','command error','status=Error','EXC_BAD_ACCESS'])
   for key,e in shots.items():
    r=e['position'];t=e['extra']
    expect=int(arm in ('SEA','B') and not seq and int(key)%14==10)
    assert e['skip']==expect
    angles.append(dict(block=tag,slot=j+1,label=label,arm=arm,order=u['order'],period=p,q=q,mode=mode,lib=e['lib'],loc=key,scene=r['scene'],frame=e['frame'],t=r['t'],x=r['x'],y=r['y'],z=r['z'],speed=r['speed'],gear=t.get('gear',''),agl=t.get('agl',''),throttle=t.get('throttle',''),thermal=r['thermal'],stream=r['streaming'],shot_hidden=e['skip'],shot_planar=e['planar'],run_hidden=stat['hidden_sea'],sha=stat['hashes']['data/'+key+'.png'],path=str(e['file'])))
   if mode=='photos':
    warm=path/'data/warmup';key=next(iter(shots))
    assert len(table(warm/'flight.csv'))==1
    assert vector(table(warm/'flight.csv')[0],stamp)==pose[0]
    a=compare(warm/(key+'.png'),shots[key]['file'])
    v.append(dict(kind='warmup',mode=mode,period=p,q=q,loc=key,first=label+'-cold',other=label,arm=arm,other_arm=arm,proof_at_shot='',**a))
   batches.setdefault((mode,p,q,shot),[]).append((tag,label,arm))
   if p in (0,1) and q==1 and shot is None and (mode,p) not in previous:
    src=oldphoto(mode,p)
    name='v217_'+src.parent.name
    sources[name]=poses(src,seq,previous=True)
    previous[mode,p]=name
 return angles,v,sources,batches,previous
def analyze():
 shots,rows,sources,groups,old=picture_sets()
 seen=set()
 for (mode,p,q,shot),batch in groups.items():
  def add(kind,left,right):
   tag,s1,a=left;btag,s2,b=right
   if (s1,s2)in seen or (s2,s1)in seen:return
   seen.add((s1,s2))
   pos1,x=sources[s1];pos2,y=sources[s2]
   assert pos1==pos2 and x.keys()==y.keys(),(s1,s2)
   for key in x:
    l=x[key];r=y[key]
    d=compare(l['file'],r['file'])
    assert (d['w'],d['h'])==(2853,2007)
    if tag!='217'and l['lib']!=r['lib']:libmix=1
    else:libmix=0
    h=int(1 in (l['skip'],r['skip']))
    rows.append(dict(kind=kind,mode=mode,period=p,q=q,loc=key,first=s1,other=s2,arm=a,other_arm=b,proof_at_shot=h,library_changed=libmix,frame=l['frame'],first_thermal=l['position']['thermal'],other_thermal=r['position']['thermal'],**d))
  for l,r in itertools.combinations(batch,2):
   if l[0]==r[0]:
    kind='repeat' if l[2]==r[2] else 'within'
    if r[2]=='A':add(kind,r,l)
    else:add(kind,l,r)
  for arm in ('A','B','SEA','M03'):
   group=[b for b in batch if b[2]==arm]
   for u in group[1:]:add('between',group[0],u)
  for l,r in itertools.product(batch,batch):
   if l[2]=='M03' and r[2]=='B':add('M03vsB',l,r)
  if (mode,p)in old and q==1 and shot is None:
   for b in batch:
    if b[2]=='A':add('v217',('217',old[mode,p],'A'),b)
 stats=[]
 for (m,p,q,k,a,b),data in itertools.groupby(sorted(rows,key=keyer),key=keyer):
  d=list(data)
  v=dict(mode=m,period=p,q=q,kind=k,arm=a,other_arm=b,pairs=len(d),locations=len({r['loc']for r in d}),true_skips=sum(r['proof_at_shot']==1 for r in d),differ=sum(r['changed']>0 for r in d),alpha=sum(r['alpha']for r in d),peak=max(r['peak']for r in d),gt8=sum(r['gt8']for r in d),changed=sum(r['changed']for r in d),exact_files=sum(r['shaA']==r['shaB']for r in d))
  stats.append(v)
  print(m,p,q,k,a,b,'skip',v['true_skips'],'nonzero',v['differ'],'/',v['pairs'],'peak',v['peak'],'gt8',v['gt8'])
 save('image-locations',shots);save('image-pairs',rows);save('image-summary',stats)
 bad=[r for r in rows if r['kind']=='within'and r['proof_at_shot']==1 and (r['changed'] or r['alpha'])and r['other_arm']=='SEA']
 assert not bad,bad[:1]
 return stats
def keyer(r):return tuple(r[k]for k in ('mode','period','q','kind','arm','other_arm'))
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Checks disabled')
 analyze()
