"""Live callbacks at irregular intervals. The old comparison frames use actual t
and nearest motion within tolerance, with never more than one use of each frame.
Alignment does not imply matching geometry page sets on 218."""
from metrics218 import *
from statistics import stdev
def flight(label):
 run=P/'runs'/label
 meta=json.loads((run/'run.json').read_text())
 s=json.loads((run/'complete.json').read_text())
 assert meta['mode'] in ('timing','shock','nora','city')
 loc=run/'data'
 for path in ['run.json','data/flight.csv','data/route218.csv']:
  assert sha(run/path)==s['hashes'][path]
 assert meta['receipt']==sha(P/'receipt.json')
 f=table(loc/'flight.csv');a=table(loc/'route218.csv')
 nora_mode=meta['mode']=='nora'
 n=table(loc/'nora.csv')if nora_mode else [{}]*len(f)
 assert len(f)==len(a)==len(n) and len(a)==s['rows']
 pos=[]
 for j,(x,y,r) in enumerate(zip(f,a,n)):
  assert int(y['serial'])==j+1 and x['rt']=='1'and x['low_power']=='0'and y['arm']==meta['arm']
  if nora_mode:
   assert x['t']==r['t'] and int(y['planar'])+int(y['hidden_sea'])==1 and r['aircraft']=='Arc07'
   x.update(r)
  x.update(y)
  x['i']=j;x['time']=float(x['t'])
  x['ms']=delta('gpu_start_s','gpu_end_s',x)
  x['late']=1000*(float(x['present_s'])-float(x['gpu_end_s']))
  if int(x['uploads']):pos.append(x['time'])
  if j and present(f[j-1]) and present(x):
   x['gap']=(present(x)-present(f[j-1]))/1e5
  else:x['gap']=None
 for x in f:
  x['busy']=int(any(abs(x['time']-t)<=.100001 for t in pos))
 if nora_mode:
  assert all(x['time']<y['time'] for x,y in zip(f,f[1:]))
  active=[r['i'] for r in f if r['hidden_sea']=='1']
  if meta['arm']=='SEA':
   assert active and active==list(range(active[0],len(f)))
   assert 18.49<=f[active[0]]['time']<18.90
  else:assert meta['arm']=='A' and not active
 return base(meta,s,label),f
def bytime(a,b):
 # Correlate at nearly the same *real flight time*. Avoid interpolated timings
 # and duplicates. One-to-one, mutual nearest, same camera, heat and RT library.
 def nn(u,v):
  ts=[r['time'] for r in v];m={}
  for j,t in enumerate(u):
   n=bisect.bisect_left(ts,t['time'])
   m[j]=min([k for k in (n-1,n)if 0<=k<len(ts)],key=lambda k:abs(ts[k]-t['time']))
  return m
 left,right=nn(a,b),nn(b,a)
 for j,k in left.items():
  if right[k]!=j:continue
  u,v=a[j],b[k]
  secs=abs(u['time']-v['time'])
  if secs>.0125 or u['id']!=v['id'] or u['library']!=v['library']:continue
  d=math.dist([float(u[c]) for c in ['cx','cy','cz']],[float(v[c]) for c in ['cx','cy','cz']]) if 'cx'in u else math.dist([float(u[c])for c in 'xyz'],[float(v[c])for c in 'xyz'])
  if d>4.0:continue
  if u['thermal']!=v['thermal'] or u['thermal'] in ('3','-1'):continue
  yield u,v,secs,d
def strata(A,B):
 t={'present':[],'proof':[],'clean':[]}
 for a,b,secs,d in bytime(A,B):
  t['present'].append((a,b,secs,d))
  if b['hidden_sea']=='1' and a['planar']=='1':t['proof'].append((a,b,secs,d))
  if not a['busy']and not b['busy'] and a['streaming']==b['streaming']=='0':
   t['clean'].append((a,b,secs,d))
 return t
def pair_stats(data,label):
 x=dict(label,pairs=len(data))
 if not data:return x
 x.update(dt_max_ms=1000*max(z[2] for z in data),camera_delta_max=max(z[3] for z in data),
  sea_matches=sum(v[1]['hidden_sea']=='1' for v in data),heat=heatstr([v[0] for v in data]))
 for k in ['ms','encode_ms','cpu_ms','drawable_ms','late','gap']:
  diffs=[float(a[k])-float(b[k])for a,b,_,_ in data if a[k]!=None and b[k]!=None]
  if diffs:x.update(cuts(k+'_benefit',diffs))
 return x
def units(name):
 src=P/'batches'/(name+'.start.json')
 j=json.loads(src.read_text())
 ok=json.loads(src.with_name(name+'.ok.json').read_text())
 assert j['receipt']==sha(P/'receipt.json')and sha(src)==ok['source']
 assert {t[0]:sha(P/'runs'/t[0]/'complete.json')for t in j['cases']}==ok['results']
 return j
def complete():
 pts=[];pair=[];summary=[];trans=[]
 for k in sorted((P/'batches').glob('*.ok.json')):
  j=units(k.name.split('.')[0])
  spec=j['cases'][0]
  if spec[1]not in ('nora','timing','shock','city'):continue
  if spec[1]!='nora'and len(j['cases'])==1:continue
  paths=[flight(case[0])for case in j['cases']]
  windows=W if spec[1]=='nora'else {'full':(0.,60.),'entry':(0,.2),'upto500ms':(.2,.5),'steady':(.5,60.),'ending':(7.8,274/30)}
  order=j['order']
  for ident,frames in paths:
   ix=[i for i,v in enumerate(frames)if v['hidden_sea']=='1']
   z=[r for r in frames if r['time']>=0]
   changes=[t for o,t in zip(frames,frames[1:])if o['hidden_sea']!=t['hidden_sea']]
   trans.append(dict(ident,block=j['id'],order=order,thermal=heatstr(z),from_time=frames[ix[0]]['time']if ix else '',last_time=frames[ix[-1]]['time']if ix else '',toggles=len(changes),restores=sum(v['hidden_sea']=='0'for v in changes),formal_active=sum(int(r['hidden_sea'])for r in z),formal_n=len(z),all_active=len(ix),all_n=len(frames),**get(z)))
  if order not in ('ABBA','BAAB','AAAA'):continue
  pick='ABBA' if order=='AAAA' else order
  for window,(lo,hi) in windows.items():
   a=[[r for r in f if lo<=r['time']<hi]for _,f in paths]
   if not all(len(h)>2 for h in a):continue
   ident=dict(block=j['id'],order=order,mode=spec[1],id=spec[-1]or'Nora',window=window,p=spec[2],q=spec[4],treatment=paths[pick.index('B')][0]['arm'])
   rows=[summarize(i,window,m,True) for (i,_),m in zip(paths,a)]
   hot=set(v['thermal']for f in a for v in f)
   row=dict(ident,single_heat=int(len(hot)==1 and hot<={'0','1','2'}),temperatures=' / '.join(h['heat']for h in rows))
   for key in ('fps','gap_95','gap_99','gpu_mean','gpu_95','gpu_99','gpu_idle_pct','gpu_to_show_med','encode_mean','worst_frames','top_mib','uploads'):
    c,d=([s[key]for p,s in zip(pick,rows)if p==x and key in s]for x in 'AB')
    if min(len(c),len(d))<2:continue
    row[key+'_A']=mean(c);row[key+'_B']=mean(d)
    row[key+'_benefit']=(mean(c)-mean(d))*(-1 if key in ['fps','worst_frames']else 1)
    row[key+'_spread']=max(abs(c[0]-c[1]),abs(d[0]-d[1]))
   summary.append(row)
   for n in [0,2]:
    l,r=(n,n+1) if pick[n]=='A' else (n+1,n)
    for key,matched in strata(a[l],a[r]).items():
     if key=='proof' and not matched:continue
     pair.append(pair_stats(matched,dict(ident,slice=key,sequence=pick[n:n+2],control=paths[l][0]['label'],other=paths[r][0]['label'])))
   for k0 in ['clean','pending','uploads','all']:
    for (i,_),frames in zip(paths,a):
     u=[r for r in frames if {'all':True,'pending':r['streaming']=='1','uploads':r['busy'],'clean':r['streaming']=='0' and not r['busy']}[k0]]
     if not u:continue
     pts.append(dict(ident,label=i['label'],arm=i['arm'],slice=k0,samples=len(u),heat=heatstr(u),**cuts('gpu',[r['ms']for r in u]),**cuts('wait',[r['late'] for r in u]),**cuts('interval',[r['gap']for r in u if r['gap']!=None])))
 for file,v in [('motion-pairs',pair),('motion-batches',summary),('motion-upload',pts),('motion-proof',trans)]:save(file,v)
 return summary
if __name__=='__main__':
 for r in complete():
  if r['window']=='full':
   print(r['block'],r['single_heat'],r['order'],round(r['fps_benefit'],3),round(r['gap_95_benefit'],3),round(r['gpu_mean_benefit'],3))
