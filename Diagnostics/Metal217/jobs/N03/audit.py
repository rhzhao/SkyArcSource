"""Read only existing fixed Metal217 Q03 results. Run with python3 -B from N03."""
from pathlib import Path
from collections import Counter,defaultdict
from statistics import fmean as mean
from math import ceil
import hashlib,csv,json
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
K=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render031')
N=D/'nora'
def read(p): 
 with p.open() as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def emit(p,rows):
 with open(p,'w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def cfg(p):return (p/'q03_config.txt').read_text()
base=N/'Capture02-1-1-time-qall3'
m=json.loads((base/'run.json').read_text())
assert (K/'Q03/probe.rs').read_bytes()==(D/'glass3/graphics/src/apple/rqueue.rs').read_bytes()
assert m['libs']=={p.name:sha(p) for p in (D/'proof/Capture02').glob('*.metal')}
assert m['route']==sha(D/'lab/graphics/src/apple/route/nora.rs')==sha(D/'glass3/graphics/src/apple/route/nora.rs')
q=(D/'kernels/v3/queue.metal').read_text()
aa=(D/'proof/AA/hardware.metal').read_text()
raw=aa[aa.index('metal::float2 nativeAny('):aa.index('metal::float4 material(\n    float index_2,')]
assert raw in (D/'proof/AA/clear_dusk.metal').read_text()
assert q=='#include <metal_stdlib>\n#include <metal_raytracing>\nusing namespace metal;\nusing namespace metal::raytracing;\n'+raw+(K/'Q03/probe.metal').read_text()
h=0xcbf29ce484222325
for b in q.encode():h=((h^b)*0x100000001b3)&0xffffffffffffffff
finger=f'msl_bytes={len(q.encode())} msl_fnv={h:016x}'
print(finger,sha(D/'kernels/v3/queue.metal'))
V=['A',"A'",'B','C']
vv=read(base/'q03_verify.csv')
assert len(vv)==3450
F=range(-60,630); T=range(630)
stats={}
for i in F:
 rows=vv[(i+60)*5:(i+61)*5]; a=rows[0]
 assert [r['variant'] for r in rows]==V+['ALL']
 assert rows[-1]['sig0']==rows[-1]['sig1']=='equal'
 for r in rows:
  assert int(r['frame'])==i and int(r['encode'])==i+61 and r['pass']=='1' and r['tol']=='0'
  if r['variant']=='ALL':continue
  for k in r:
   if k.startswith('bad_') or k in 'lost dup spurious oob dist_bits dist_tol max_diff_m hitmiss id_tie id_other narrow_id overflow overflow_batches'.split():assert float(r[k])==0
   if k not in ['variant','queued','max_batch','overflow_exercised']:assert r[k]==a[k]
  assert r['ref_hits']==r['narrow'] and r['written']==r['valid']
  assert sum(int(v) for k,v in r.items() if k.startswith('valid_'))==int(r['valid'])
  if r['variant']!='A':assert r['queued']==r['valid'] and int(r['max_batch'])<=256
 stats[i]={k:int(v) for k,v in a.items() if k.startswith('valid') or k in ['narrow','ref_hits']}
windows=dict(warm=range(-60,0),flight=T,first=range(6),second=range(6,15),stable=range(15,630),port=range(186,216),dome=range(258,288),lake=range(429,459),east=range(489,519),over=range(534,564),exit=range(564,630),east504=[504])
def sums(z):return {k:sum(stats[i][k] for i in z) for k in stats[0]}
emit('rays.csv',[dict(window=w,n=len(z),**sums(z)) for w,z in windows.items()])
print('valid range',min((s['valid'],i) for i,s in stats.items()),max((s['valid'],i) for i,s in stats.items()))
# independent integer reference for 333x257 fixture
bins=Counter();hits=0;use=Counter()
for i in range(333*257):
 x,y=i%333,i//333
 h=(i*0x9e3779b1&0xffffffff)^0x3abc91
 h=((h^(h>>15))*0x85ebca6b)&0xffffffff;h^=h>>13
 if x>=160 and h%5==0:continue
 bins[x//16,y//16]+=1
 c=(h>>3)%4096
 hits+=((c%64+c//64)%2==0 and i%11>=3)
 use[[0,0,0,1,2,3,4,4,4,5,6,7,8][(x//16+y//16*3+i)%13]]+=1
print('fixture',sum(bins.values()),hits,sorted(use.items()))
for p in sorted((D/'queuecheck3').iterdir()):
 assert finger in cfg(p)
 if not (p/'q03_verify.csv').exists():
  print(p.name,Counter(r['status'] for r in read(p/'q03_timing.csv')));continue
 for r in read(p/'q03_verify.csv'):
  if r['variant']=='ALL':assert r['pass']=='1';continue
  assert int(r['valid'])==sum(bins.values()) and int(r['ref_hits'])==hits
  assert [int(v) for k,v in r.items() if k.startswith('valid_')]==[use[k] for k in range(9)]
  if r['variant']!='A':
   cap=int(r['cap'])
   assert int(r['queued'])==sum(min(v,cap) for v in bins.values())
   assert int(r['overflow'])==sum(max(0,v-cap) for v in bins.values())
   assert int(r['overflow_batches'])==sum(v>cap for v in bins.values())
  if r['inject']=='none':assert r['pass']=='1' and r['dist_bits']=='9381' and r['dist_tol']=='0'
  else:assert r['detected']=='yes' and r['pass']=='0'
def pct(x,p):return sorted(x)[ceil(p*len(x))-1]
def meanfields(d,idx):
 return {k:round(mean(d[i][k] for i in idx),7) for k in d[0]}
runs={}; state={};rows=[];measure=[];scales=[];gaps=[]
order=['empty','A','A','empty']+V+V[::-1]+V[::-1]+V
for no,var in [(0,'all')]+list(enumerate(order,1)):
 tag='qall3' if not no else f'q{0 if no<=4 else 1 if no<=12 else 2}{no:02}q_'+var.replace("'","p")
 p=N/('Capture02-1-1-time-'+tag)
 j=json.loads((p/'run.json').read_text())
 assert all(j[k]==m[k] for k in ('aircraft','exe','exe_name','libs','route','sea'))
 assert (p/'ok').exists() and 'test result: ok' in (p/'log').read_text() and not (p/'q03_error.txt').exists()
 assert finger in cfg(p) and 'size=1536x1081' in cfg(p) and 'cap=256' in cfg(p) and 'split=1' in cfg(p)
 raw=read(p/'raw.csv'); res=read(p/'resident.csv')
 assert [int(r['frame']) for r in raw]==[int(r['frame']) for r in res]==list(F)
 state[no]={i:(tuple(r[k] for k in list(r)[:19]),r['pending'],r['proof'],r['skip'],r['planar'],t['keys']) for i,r,t in zip(F,raw,res)}
 assert all(state[no][i][0]==state[0][i][0] and state[no][i][2:5]==('0','0','1') for i in T)
 t=read(p/'q03_timing.csv')
 if var=='empty':
  print(tag,Counter(r['status'] for r in t));continue
 assert len(t)==690*(15 if not no else 2 if var=='A' else 3)
 by=defaultdict(dict)
 for r in t:
  i=int(r['frame']); s,e,n=int(r['start_tick']),int(r['end_tick']),int(r['ticks'])
  assert r['status']=='ok' and n==e-s and n>0 and i+61==int(r['encode'])
  scale=float(r['ns_per_tick'])
  assert abs(n*scale/1e6-float(r['ms']))<=.00000051+n*.00000051/1e6
  assert r['arm']==('verify' if no==0 else 'performance')
  by[i,r['variant']][r['phase']]=r
  if no and i>=0:scales.append(scale)
 d={}
 for i,r in zip(F,raw):
  for v in V if not no else [var]:
   b=by[i,v]; a='direct' if v=='A' else 'enqueue';l='direct' if v=='A' else 'drain'
   assert b[a]['start_tick']==b['total']['start_tick'] and b[l]['end_tick']==b['total']['end_tick']
   if not no: assert 'check' in b;continue
   g=0 if v=='A' else int(b[l]['start_tick'])-int(b[a]['end_tick'])
   if i>=0 and v!='A':gaps.append((g,tag,i))
   d[i]=dict(total=float(b['total']['ms']),enqueue=0 if v=='A' else float(b[a]['ms']),trace_write=float(b[l]['ms']),gap_ticks=g,gpu=float(r['gpu_ms']),cpu=float(r['encode_ms']))
 if not no:continue
 runs[no]=d
 for w,z in windows.items():
  x=[d[i]['gpu'] for i in z];y=[d[i]['total'] for i in z]
  measure.append(dict(tag=tag,window=w,n=len(z),**meanfields(d,z),p95_gpu=pct(x,.95),p99_gpu=pct(x,.99),p95_total=pct(y,.95),p99_total=pct(y,.99),peak_alloc=max(int(raw[i+60]['allocated']) for i in z),slow30_ms=max((mean(x[j:j+30]) for j in range(len(x)-29)),default='')))
emit('runs.csv',measure)
print('gaps',len(gaps),sum(g<0 for g,*_ in gaps),min(gaps),max(gaps),'scale',min(scales),max(scales))
groups=[[5,6,7,8],[12,11,10,9],[16,15,14,13],[17,18,19,20]]
def contrast(a,b,label):
 for filt in ['pose_heat','resident_pending']:
  for w,z in windows.items():
   if w=='warm':continue
   match=[i for i in z if state[a][i]==state[b][i]]
   zz=z if filt=='pose_heat' else match
   if not zz:continue
   diff={k:round(mean(runs[b][i][k]-runs[a][i][k] for i in zz),7) for k in runs[a][0]}
   rows.append(dict(pair=label,base=a,trial=b,filter=filt,window=w,n=len(zz),**diff))
for a,b,c,d in groups:
 for p,o,s in [(a,b,'Ap-A'),(b,c,'B-Ap'),(c,d,'C-B'),(a,d,'C-A'),(a,c,'B-A')]:contrast(p,o,s)
for g,h in [(groups[0],groups[1]),(groups[2],groups[3])]:
 for a,b in zip(g,h):contrast(a,b,'same')
contrast(2,3,'same')
emit('delta.csv',rows)
print('common16',sum(len({state[j][i] for j in range(5,21)})==1 for i in T))
for name in ['Ap-A','B-Ap','C-B','C-A','B-A','same']:
 for filt in ['pose_heat','resident_pending']:
  sel=[r for r in rows if r['window']=='flight' and r['filter']==filt and r['pair']==name]
  print(name,filt,[r['n'] for r in sel],[(k,round(mean(r[k] for r in sel),6),[round(r[k],5) for r in sel]) for k in ['total','enqueue','trace_write','gpu']])
for w in ['port','dome','lake','east','over','exit']:
 print(w,[round(mean(r['total'] for r in rows if r['window']==w and r['filter']=='pose_heat' and r['pair']==name),5) for name in ['Ap-A','B-Ap','C-B','C-A']])
common=[i for i in T if len({state[j][i] for j in range(5,21)})==1]
print('common incl verify',sum(state[0][i]==state[5][i] for i in common))
print('common resident alone',sum(len({state[j][i][-1] for j in range(5,21)})==1 for i in T))
print('pending alone',sum(len({state[j][i][1] for j in range(5,21)})==1 for i in T))
print('all heat',Counter(s[0][-1] for d in state.values() for s in d.values()))
for window,z in [('all',T),('common',common),('nonzero',range(562)),('exit',windows['exit'])]:
 print(window)
 for j,v in enumerate(V):
  ids=[g[j] for g in groups]
  print(v,*[round(mean(runs[id][i][key] for id in ids for i in z),6) for key in runs[5][0]])
print('zero run',sum(stats[i]['valid']==0 for i in T))
print('all valid',sums(F))
for key in ['A','Ap','B','C']:
 s=[r for r in measure if r['window']=='flight' and r['tag'].endswith('_'+key) and r['tag'][1]!='0']
 print(key,*[round(mean(r[k] for r in s),6) for k in ['p95_total','p99_total','p95_gpu','p99_gpu','slow30_ms','peak_alloc']])
print('all matched heat and resident for C-B:')
for a,b,c,d1 in groups:
 x=[i for i in T if state[c][i]==state[d1][i]]
 print(c,d1,len(x),sum(runs[c][i]['total']>runs[d1][i]['total'] for i in x))
print('per-run heat/pending disagreements')
for a,b in [(g[k],g[k+1]) for g in groups for k in range(3)]:
 print(a,b,Counter((state[a][i][-1]!=state[b][i][-1],state[a][i][1]!=state[b][i][1]) for i in T))
for j in (0,2):
 for w,z in [('flight',T),('common',common)]:
  print('round',j//2+1,w,[(v,*[round(mean(runs[g[k]][i][f] for i in z for g in groups[j:j+2]),6) for f in ('total','gpu')]) for k,v in enumerate(V)])
for no in (1,2,3,4):
 raw=read(next(N.glob(f'Capture02-1-1-time-q0{no:02}q_*'))/'raw.csv')
 print('q0',no,mean(float(r['gpu_ms']) for r in raw[60:]))
print('match per segment',[(w,len(set(z)&set(common))) for w,z in windows.items()])
# Record which frames are excluded from the shared intersection.
emit('alignment.csv',[{'frame':i,'resident_sets':len({state[j][i][-1] for j in range(5,21)}),'pending_values':len({state[j][i][1] for j in range(5,21)}),'common':int(i in common),'verify_valid':stats[i]['valid']} for i in T])
for w,z in windows.items():
 if w in ('warm','flight','stable','first','second','east504'):continue
 ix=sorted(set(z)&set(common))
 print('shared',w,len(ix),[round(mean(runs[g[k+1]][i]['total']-runs[g[k]][i]['total'] for i in ix for g in groups),5) for k in range(3)])
print('full batches',sum(r['variant']=='B' and int(r['frame'])>=0 and r['max_batch']=='256' for r in vv))
print('matched zero valid',len(set(common)&set(range(562,630))))
