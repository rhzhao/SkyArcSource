"""Offline display windows. Usage: python3 -IB steady_windows.py /path/to/delivery new_dir"""
import csv, json, hashlib, sys, statistics, bisect, collections, math
from decimal import Decimal
from pathlib import Path
HZ=10**8
CUTS=(0,500,1000,2000)
METRICS='fps worst p95_ms p99_ms longest_ms'.split()
def require(ok,why):
 if not ok:raise ValueError(why)
def ticks(s):
 v=Decimal(s)*HZ
 require(v.is_finite() and int(v)==v,'clock precision')
 return int(v)
def read(p):
 with p.open(encoding='utf-8',newline='')as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,items):
 with p.open('x',encoding='utf-8',newline='')as f:
  w=csv.DictWriter(f,items[0].keys(),lineterminator='\n');w.writeheader();w.writerows(items)
def window(fs,cut):
 # Frame = serial, route, present, uploads, charged_bytes, GPU start, GPU end
 a=[x for x in fs if cut*100000<=x[1]<21*HZ]
 p=[x[2] for x in a];n=len(a)
 require(n>1 and p[0]>0 and all(x<y for x,y in zip(p,p[1:])),'nonpositive display gap')
 require(all(y[0]==x[0]+1 for x,y in zip(a,a[1:])),'skipped endpoint')
 durations=[y-x for x,y in zip(p,p[1:])]
 s=sorted(durations)
 def quant(q):
  i,y=divmod((n-2)*q,100)
  return ((100-y)*s[i]+y*s[min(i+1,n-2)])/10000000
 j=0;low=n;starts=[]
 for i,left in enumerate(p):
  if left+HZ>p[-1]:break
  while j<n and p[j]<=left+HZ:j+=1
  count=j-1-i
  if count<low:low=count;starts=[]
  if count==low:starts.append((i,j-1))
 require(starts,'short flight')
 lo,hi=starts[0]
 k=durations.index(s[-1])
 return dict(cut_ms=cut,first=a[0][0],first_t=a[0][1]/HZ,last=a[-1][0],last_t=a[-1][1]/HZ,
             frames=n,intervals=n-1,elapsed_s=(p[-1]-p[0])/HZ,fps=(n-1)*HZ/(p[-1]-p[0]),p95_ms=quant(95),p99_ms=quant(99),
             longest_ms=s[-1]/100000,long_from=a[k][0],long_to=a[k+1][0],long_t=a[k][1]/HZ,long_uploads=a[k+1][3],
             worst=low,ties=len(starts),eligible_starts=i+int(left+HZ<=p[-1]),first_min_t=a[lo][1]/HZ,first_min_serial=a[lo][0],
             last_min_serial=a[hi][0],open_tick=p[lo],close_tick=p[lo]+HZ,last_tied_start=a[starts[-1][0]][1]/HZ,
             uploads=sum(r[3] for r in a),upload_frames=sum(r[3]>0 for r in a),charged_bytes=sum(r[4] for r in a),gpu_p50_ms=statistics.median([r[6]-r[5] for r in a])/100000)
def check():
 def f(points):return [(i,rt,pt,0,0,0,1)for i,(rt,pt) in enumerate(points,1)]
 g=f([(-HZ,2),(0,HZ),(HZ//2,2*HZ),(HZ,3*HZ),(HZ+1,3*HZ+1),(HZ*2,HZ*4),(HZ*3,HZ*6)])
 a=window(g,1000);require(a['first']==4 and a['intervals']==3 and a['worst']==0 and a['first_min_t']==2,'boundary')
 require(window(g,500)['frames']==5,'inclusion')
 require(window(g[:-1],1000)['worst']==2,'closed right')
 for fs in [g[:2],g[:4]+g[5:],g+[g[-1]],g[:3]+[(4,HZ,HZ,0,0,0,1)]+g[4:]]:
  try:window(fs,0)
  except ValueError:continue
  raise ValueError('bad input accepted')
def compare(g,k):
 v=[statistics.fmean(x[k]for x in g if x['letter']==arm) for arm in 'AB']
 return *v,(v[1]-v[0])*(1 if k in ('fps','worst') else -1)
def design(r):
 return (r['stage'] if r['stage'] in ('balanced','native') else 'engineering',*(r[k] for k in 'build lock version package model os os_build gpu rt spatial_fx replay p q dimensions library resources content seal_version heat_run power_run'.split()))
def run(root,to):
 check();src=root/'timing';takes=read(src/'runs.csv');idx={r['run']:r for r in read(src/'frame-index.csv')}
 base={r['run']:r for r in read(root/'slow/exposures.csv')};same={r['run']:r for r in takes}
 require(len(base)==len(idx)==len(takes)==len(same)==139 and idx.keys()==base.keys()==same.keys(),'inventory')
 items=[];total=0;checks=0
 for r in takes:
  rid=r['run'];d=src/r['frames_path'];cert=idx[rid]
  require('frames/'+rid==cert['files']==r['frames_path'] and d.resolve().parent==(src/'frames').resolve(),'unsafe path')
  for name in ['flight.csv','nora.csv']:require(sha(d/name)==cert[name],'hash')
  fl=read(d/'flight.csv');no=read(d/'nora.csv')
  require(len(fl)==len(no)==int(r['frames']),'frame count')
  fs=[];total+=len(fl)
  for i,(x,y) in enumerate(zip(fl,no),1):
   t=ticks(x['t']);p=ticks(x['present_s']);gs=ticks(x['gpu_start_s']);ge=ticks(x['gpu_end_s'])
   require(x['t']==y['t'] and int(y['serial'])==i and x['id']==y['id'] and y['present_seen']=='1' and x['status']=='4' and (t<0 or p>=ge>gs>0),'invalid endpoints')
   require(not fs or t>fs[-1][1],'route')
   fs.append((i,t,p,int(y['uploads']),int(y['charged_bytes']),gs,ge))
  common={k:r[k] for k in 'run block build p q stage order slot letter arm candidate repeat valid_flight usable_block block_issues heat_run power_run drift cross dimensions frames_path preroll_frames'.split()}
  for cut in CUTS:
   w=window(fs,cut);items.append({**common,**w})
   require(w['worst']==int(base[rid]['after_'+str(cut) if cut else 'minimum']),'worst second');checks+=1
   if cut<=500:
    pre='all_' if cut==0 else 'steady_'
    for k in ['frames','fps','worst','p95_ms','p99_ms','longest_ms','uploads','upload_frames','upload_bytes']:
     require(abs(float(r[pre+k])-w['charged_bytes' if k=='upload_bytes' else k])<.000006,k);checks+=1
 blocks=collections.defaultdict(list)
 for item in items:
  if item['usable_block']=='True':blocks[item['block'],item['cut_ms']].append(item)
 require(len(blocks)==124,'eligible groups')
 paired=[]
 for (b,cut),g in blocks.items():
  g.sort(key=lambda r:int(r['slot']));r=g[0];key=design(same[r['run']])
  require(len(g)==4 and ''.join(x['letter'] for x in g)==r['order'] and all(x['valid_flight']=='True' and design(same[x['run']])==key for x in g),'invalid pair')
  pool=[h for (bn,c),h in blocks.items() if c==cut and h[0]['candidate']=='A' and design(same[h[0]['run']])==key]
  first={}
  for h in pool:first.setdefault(h[0]['order'],h)
  for scope,controls in [('first_valid_per_order',list(first.values())),('all_valid',pool),('no_warning',[h for h in pool if h[0]['drift']=='False'])]:
   ready={h[0]['order']for h in controls}=={'ABBA','BAAB'}
   for k in METRICS:
    a,f,v=compare(g,k);n=max(abs(compare(h,k)[2])for h in controls)if ready else None
    paired.append(dict(block=b,cut_ms=cut,metric=k,scope=scope,build=r['build'],p=r['p'],q=r['q'],stage=r['stage'],candidate=r['candidate'],order=r['order'],repeat=r['repeat'],heat=r['heat_run'],power=r['power_run'],drift=r['drift'],A=a,B=f,gain=v,controls='|'.join(h[0]['block']for h in controls),N=n,over_noise=v>n if ready else None,adverse=v< -n if ready else None,clean_pair=ready and r['drift']=='False'))
 overview=[]
 cohorts={'day_bal_AA':['balB1','balB2'],'dusk_bal_AA':['balD1r','balD2'],'day_nat_AA':['natB1r','natB2'],'dusk_nat_AA':['natD1','natD2'],'dusk_nat_rep':['natD1r','natD2r'],'day_bal_confirm':['balF1','balF2'],'day_bal_repeat':['balF1r'],'dusk_bal_deepen':['fDr','fDreverse'],'day_bal_deepen':['fBreve','fBr2']}
 for label,bn in cohorts.items():
  for c in CUTS:
   members=sum([blocks[b,c] for b in bn],[])
   require(len({design(same[x['run']]) for x in members})==1,'mixed cohort')
   for arm in sorted({x['arm']for x in members}):
    rows=[r for r in members if r['arm']==arm];r=rows[0]
    overview.append(dict(cohort=label,cut_ms=c,p=r['p'],q=r['q'],arm=arm,n=len(rows),blocks='|'.join(bn),**{k:statistics.fmean(x[k] for x in rows)for k in METRICS+['uploads','charged_bytes']},worst_min=min(x['worst']for x in rows),worst_max=max(x['worst']for x in rows),oldtown_fps=statistics.fmean(float(same[x['run']]['oldtown_fps'])for x in rows),east_fps=statistics.fmean(float(same[x['run']]['east_fps'])for x in rows),drift=sum(x['drift']=='True'for x in rows)))
 require(total==70979 and not any(x['clean_pair']for x in paired),'unexpected inventory')
 to.mkdir();write(to/'runs.csv',items);write(to/'paired.csv',paired);write(to/'overview.csv',overview)
 facts=dict(raw=total,formal=sum(w['frames']for w in items if w['cut_ms']==0),checks=checks,source=sha(src/'runs.csv'),index=sha(src/'frame-index.csv'),cuts=[dict(cut_ms=cut,runs=len(takes),frames=sum(x['frames']for x in items if x['cut_ms']==cut),usable=sum(x['usable_block']=='True' for x in items if x['cut_ms']==cut),has_uploads=sum(x['uploads']>0 for x in items if x['cut_ms']==cut),best_second=max(x['worst'] for x in items if x['cut_ms']==cut)) for cut in CUTS])
 (to/'audit.json').write_text(json.dumps(facts,indent=2)+'\n');print(facts)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
