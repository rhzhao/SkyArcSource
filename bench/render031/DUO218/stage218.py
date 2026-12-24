"""Duo repeat-aligned per-encoder diagnostics, explicitly distinct from flight timing.
Require exact pose, room for intermittent stages and absence of elided reflections.
The duration of stages that run in parallel cannot be added to get wall time.
"""
from time218 import units
from metrics218 import *
from itertools import chain
from functools import lru_cache
from copy import deepcopy
MODULES={'Survey and flight':'main','Planar reflection':'mirror','Articulated aircraft sunlight':'craft','Foliage sunlight':'leaves','Cloud volume':'cloud','Edge AA and grade':'aa','Composite':'hud'}
def bounds(e):
 v,f=float(e['v_start_ms']),float(e['f_start_ms'])
 t,s=float(e['v_ms']),float(e['f_ms'])
 assert all(math.isfinite(x) and x>=0 for x in (v,f,s,t)) and t+s>0
 return [(v,v+t),(f,f+s)]
def union(q):
 # Use one time origin per command, include overlapping vertex and fragment work once.
 total=r=0.
 for lo,hi in sorted(q):
  total+=max(0.,hi-max(lo,r))
  r=max(r,hi)
 return total
def decode(f,a,t,enc,track,arm):
 assert len(f)==len(a)>0 and (len(f)==len(t)==690 if track else len(f)%9==0)
 ids=list(dict.fromkeys(x['id']for x in f))
 if not track:assert len(ids)*9==len(f)
 ix=[{}for _ in f]
 for v in enc:
  n=int(v['repeat'])-1 if track else 9*ids.index(v['id'])+int(v['repeat'])
  assert (track or 1<=int(v['repeat'])<=8) and 0<=n<len(f) and v['id']==f[n]['id']
  assert v['stage'] not in ix[n],(n,v)
  ix[n][v['stage']]=v
 out=[]
 for i,(row,g,st)in enumerate(zip(f,a,ix)):
  assert int(g['serial'])==i+1 and g['arm']==arm
  assert row['status']=='4'and row['rt']=='1'and row['interrupted']=='0'
  if not track and i%9==0:
   assert not st
   continue
  one=dict(row,**g)
  if track:
   one.update(t[i])
   assert one['id']==row['id'] and one['t']==row['t'] and g['planar']==t[i]['planar']
   assert one['aircraft']=='Arc07' and int(t[i]['serial'])==i+1
   assert abs(float(row['t'])-(i-60)/30)<.00001
  assert {'Survey and flight','Articulated aircraft sunlight','Composite'}<=set(st)
  expected=int(arm in ('B','SEA')and (i>=617 if track else int(row['id'])%14==10))
  assert int(g['hidden_sea'])==expected and int(g['planar'])==int('Planar reflection'in st)
  assert int(g['planar'])+expected==1
  bins={k:bounds(e)for k,e in st.items()}
  seg=list(chain.from_iterable(bins.values()))
  no_m=list(chain.from_iterable(l for k,l in bins.items()if k!='Planar reflection'))
  illum=bins.get('Planar reflection',[])
  q=dict(occupied=union(seg),raster_span=max(r for l,r in seg)-min(l for l,r in seg),mirror_alone=union(seg)-union(no_m),
         mirror_union=union(illum),overlap=sum(h-l for l,h in seg)-union(seg),gpu=delta('gpu_start_s','gpu_end_s',row),encode=float(row['encode_ms']))
  for k,prefix in MODULES.items():
   for z in ('v','f'):q[prefix+'_'+z]=float(st[k][z+'_ms']) if k in st else 0.
  assert q['mirror_alone']>=-1e-6 and q['gpu']>0
  q['main_mirror_overlap']=union(illum)+union(bins['Survey and flight'])-union(illum+bins['Survey and flight'])
  key='id period t x y z speed bank yaw pitch quality rt fx w h out_w out_h weather library'
  if track:key+=' cx cy cz agl gear throttle'
  pose=tuple(one[k] for k in key.split())
  out.append(dict(pose=pose,i=i,frame=i-60 if track else i%9,id=row['id'],t=float(row['t']),heat=int(row['thermal']),busy=int(row['streaming'])or int(int(g['uploads'])>0),uploads=int(g['uploads']),hidden=expected,planar=int(g['planar']),ms=q))
 return out
def load_case(case):
 label,m,p,k,q,shot=case
 d=P/'runs'/label
 stats=seal(*case)
 loc=d/'data'
 rd=lambda n:table(loc/(n+'.csv'))
 track=m=='nora-stages'
 a=decode(rd('flight'),rd('route218'),rd('nora') if track else [],rd('stages'),track,k)
 meta=json.loads((d/'run.json').read_text())
 return base(meta,stats,label),a
def selftest():
 d=P/'runs'/'dSta11'/'data'
 values=[table(d/(x+'.csv'))for x in ['flight','route218','nora','stages']]
 assert len(decode(*deepcopy(values),True,'A'))==690
 def negative(n):
  f,r,t,b=deepcopy(values)
  if n==0:b.append(b[0])
  if n==1:r[658]['hidden_sea']='1'
  if n==2:b[0]['f_ms']='nan'
  if n==3:t[88]['id']='09'
  if n==4:b=[e for e in b if not(e['repeat']=='622'and e['stage']=='Planar reflection')]
  if n==5:f[95]['t']='1.61'
  if n==6:r[11]['arm']='SEA'
  if n==7:f[30]['rt']='0'
  if n==8:t.pop()
  if n==9:f[40]['interrupted']='1'
  try:decode(f,r,t,b,True,'A')
  except AssertionError:return
  raise ValueError('stage control incorrectly accepted '+str(n))
 for n in range(10):negative(n)
 assert union([(2,5),(1,2),(3,6),(11,13)])==7
 assert union([])==0
 print('selftest: reference + 10 negative + 2 overlap controls passed')
def analyze():
 signals=[];segs=[];paired=[];errors=[]
 for src in sorted((P/'batches').glob('*.ok.json')):
  info=units(src.name.split('.')[0])
  mode=info['cases'][0][1]
  if mode not in ('nora-stages','stages'):continue
  track=mode=='nora-stages'
  order=info['order']
  block=info['id']
  cases=[load_case(c)for c in info['cases']]
  assert len(order)==len(cases)
  h=cases[0][0]
  assert all(m['arm']==('A'if x=='A' else 'SEA') for x,(m,_)in zip(order,cases))
  n=len(cases[0][1])
  assert all(len(rows)==n for m,rows in cases)
  windows=W if track else {s:(-1e8,1e8)for s in sorted(set(x['id']for x in cases[0][1]))}
  for ident,rows in cases:
   for r in rows:signals.append(dict(ident,block=block,**{k:v for k,v in r.items() if k not in ('pose','ms')},**r['ms']))
   for k,(lo,hi) in windows.items():
    m=[r for r in rows if (lo<=r['t']<hi if track else r['id']==k)]
    if not m:continue
    v=dict(ident,block=block,window=k,frames=len(m),hidden=sum(r['hidden']for r in m),planar=sum(r['planar']for r in m),
           thermal=str(sorted(set(r['heat']for r in m))),busy=sum(r['busy']for r in m))
    for metric in m[0]['ms']:v.update(cuts(metric,[r['ms'][metric] for r in m]))
    segs.append(v)
  if order not in ('ABBA','BAAB','ABA'):continue
  observed=[tuple(f)for f in zip(*(rows for m,rows in cases))]
  phase={x:[j for j,a in enumerate(order)if x==a] for x in ('A','B')}
  for k,(lo,hi)in windows.items():
   window=[f for f in observed if (lo<=f[0]['t']<hi if track else f[0]['id']==k)]
   good=[f for f in window if len({r['pose']for r in f})==1]
   hot=[f for f in good if len({r['heat'] for r in f})==1 and f[0]['heat'] in (0,1,2)]
   clean=[f for f in hot if not any(r['busy'] for r in f)]
   ident=dict(block=block,order=order,p=h['period'],q=h['q'],mode=mode,window=k,total=len(window),pose=len(good),same_heat=len(hot),clean=len(clean))
   if len(good)!=len(window):errors.append(dict(ident,reason='pose or library changed'))
   for key,parts in [('same_pose',good),('same_heat',hot),('clean',clean)]:
    if not parts:continue
    v=dict(ident,filter=key,frames=len(parts),changed=sum(int(f[phase['B'][0]]['hidden'])for f in parts))
    for metric in parts[0][0]['ms']:
     def val(f,a):return mean(f[j]['ms'][metric]for j in phase[a])
     diff=[val(f,'A')-val(f,'B') for f in parts]
     v[metric+'_A']=mean(val(f,'A')for f in parts)
     v[metric+'_B']=mean(val(f,'B')for f in parts)
     v.update(cuts(metric+'_delta',diff))
     for side,seq in phase.items():
      if len(seq)==2:
       v[metric+'_'+side+'_spread']=abs(mean(f[seq[0]]['ms'][metric]-f[seq[1]]['ms'][metric]for f in parts))
    paired.append(v)
  print(block,order,'pose',sum(len({r['pose']for r in f})==1 for f in observed),'of',n)
 save('stage-events',signals);save('stage-windows',segs);save('stage-aligned',paired);save('stage-disagreements',errors)
 for row in segs:
  if row['window'] in ('full','dome','lake','exit','24','10'):
   print(row['label'],row['window'],row['frames'],row['hidden'],*[round(row[k+'_med'],2)for k in ('main_v','main_f','mirror_union','main_mirror_overlap','mirror_alone','gpu')])
if __name__=='__main__':
 assert __debug__
 if '--controls' in sys.argv:selftest()
 analyze()
