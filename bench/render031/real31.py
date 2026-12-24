"""Presentation analysis. Continuous camera time is the independent variable.
Do not silently replace a missing display timestamp with GPU completion.
The fixed time windows are not re-optimized per process or per treatment."""
from data31 import *
from display31 import slowest
import bisect,itertools,re
def decode(path):
 ready=path/'checked'
 launch=json.loads((path/'launch.json').read_text());cfg=json.loads((path/'pace/pace.json').read_text())
 if 'nora' not in cfg['args']:return
 spec=json.loads((path/'flight31.json').read_text())['spec'] if (path/'flight31.json').is_file()else None
 assert cfg['write_errors']==0 and cfg['gap_s']==0 and not cfg['interrupted']
 fd=read(path/'pace/flight.csv');pc=read(path/'pace/pace.csv');nr=read(path/'pace/nora.csv')
 assert len(fd)==len(pc)==len(nr)==int(ready.read_text())
 assert '8772752 triangles'in(path/'stderr.log').read_text()
 rows=[];prev=None;init=len(fd)
 for idx,(f,p,n)in enumerate(zip(fd,pc,nr)):
  assert f['status']=='4' and f['interrupted']=='0' and p['capped']=='0'and f['weather']=='0' and f['rt']=='1'
  assert int(n['serial'])==idx+1==int(p['serial']) and all(f[k]==n[k]for k in ('t','id')) and n['aircraft']=='Arc07' and float(n['gear'])==0
  t=float(f['t']);s=float(f['present_s']);a=float(f['gpu_start_s']);b=float(f['gpu_end_s']);m=float(p['frame_media_s'])
  assert abs(float(p['present_s'])-s)<1.1e-6 and a<b
  if s<=0:assert t<0;continue
  assert prev is None or s>prev['s'] and t>prev['t']
  if t>=0:init=min(idx,init)
  row=dict(frame=idx+1,id=int(f['id']),p=int(f['period']),q=int(f['quality']),fx=int(f['fx']),rt=int(f['rt']),t=t,s=s,mt=m,start=a,end=b,
           w=int(f['w']),h=int(f['h']),heat=int(f['thermal']),lp=int(f['low_power']),pending=int(f['streaming']),
           lib=p.get('library31','unknown'),skip=p.get('proved31','unknown'),charged=int(n['charged_bytes']),mirror=int(n['planar']),
           uploads=int(n['uploads']),peak=int(p['footprint_peak_bytes'])/2**20,allocated=int(f['allocated_bytes'])/2**20,
           lag=1000*(s-m),gpu=1000*(b-a),elapsed=1000*(s-b),cpu=float(f['cpu_ms']),encode=float(f['encode_ms']),drawable=float(f['drawable_ms']),
           idle=1000*max(0.,a-prev['end']) if prev else None,
           gap=1000*(s-prev['s'])if prev else None,sample=1000*(m-prev['mt']) if prev else None)
  assert abs(row['lag']-float(p['input_proxy_ms']))<.003
  rows.append(row);prev=row
 assert len({(r['p'],r['q'],r['w'],r['h'],r['fx'],r['lib'])for r in rows})==1
 assert rows[0]['t']<-.9 and rows[-1]['t']>20.75 and sum(x['lp']for x in rows)==0
 head=rows[0]
 assert (head['w'],head['h'],head['fx'])==((1536,1081,1)if head['q']==1 else(2853,2007,0))
 assert (fd[0]['out_w'],fd[0]['out_h'])==('2853','2007')
 meta=dict(run=path.name,arm=spec['name']if spec else'A',q=head['q'],p=head['p'],lib=head['lib'],rt=1,fx=head['fx'],exe=launch['exe_sha256'],omitted_preroll=len(fd)-len(rows),
    present_init=1000*(head['s']-float(pc[0]['frame_media_s'])),before_init=cfg['startup'].get('process_to_trial_ms'),trial_first=cfg['startup'].get('trial_to_first_frame_ms'))
 return meta,rows
def window(meta,s,desc):
 out=dict(meta,window=desc,n=len(s),heat=rates(v['heat']for v in s),pending=sum(r['pending']for r in s),
          uploads=sum(r['uploads']for r in s),charged=sum(r['charged']for r in s),mirror=sum(r['mirror']for r in s),sea_skips=sum(r['skip']=='1'for r in s) if s[0]['skip']!='unknown'else None,
          memory=max(r['peak']for r in s),allocated=max(r['allocated']for r in s))
 ts=[x['s']for x in s];w,anchor=slowest(ts)
 if len(s)>1:out.update(fps=(len(s)-1)/(ts[-1]-ts[0]),duration_s=ts[-1]-ts[0])
 if anchor is not None:
  st=s[ts.index(anchor)]
  out.update(slowest=w,worst_id=st['id'],worst_t=st['t'])
 for k in ['gap','gpu','cpu','encode','lag','idle','sample','elapsed','drawable']:
  out.update(calc([r[k]for r in s if r[k]!=None],k))
 out['over_25ms']=sum(r['gap'] is not None and r['gap']>25.05 for r in s)
 out['over_33ms']=sum(r['gap'] is not None and r['gap']>33.39 for r in s)
 out['over_50ms']=sum(r['gap'] is not None and r['gap']>50.05 for r in s)
 return out
def run():
 stats=[];allseq={};grouping=defaultdict(dict);blocks=[];detail=[];full=[]
 limits=dict(preroll=(-2.,0.),entry=(0.,.2),upto500ms=(.2,.5),steady=(.5,21.),full=(0.,21.))
 for k,t in zip(['port','dome','lake','east','crest','exit'],[6.18,8.60,14.3,16.3,17.8,19.6]):limits[k]=(t,t+1.)
 for ready in sorted((D/'display').glob('*/checked')):
  path=ready.parent;got=decode(path)
  if got is None:continue
  meta,rows=got;formal=[r for r in rows if r['t']>=0]
  assert all(b['t']-a['t']<.5 for a,b in zip(formal,formal[1:]))
  allseq[path.name]={}
  for k,(lo,hi)in limits.items():
   s=[x for x in rows if lo<=x['t']<hi]
   assert s
   rs=window(meta,s,k);stats.append(rs);allseq[path.name][k]=rs
   if k=='full':full.append(rs)
  # 30 Hz aligned bins. No fabricated equidistant wall times, no interpolation.
  for idx in range(630):
   lo=idx/30;hi=(idx+1)/30
   a=[r for r in formal if lo<=r['t']<hi]
   if a:
    detail.append(dict(run=path.name,idx=idx,n=len(a),p=meta['p'],q=meta['q'],arm=meta['arm'],heat=rates(r['heat']for r in a),ready=int(all(r['pending']==0 for r in a)),upload=sum(x['uploads']for x in a),mirror=sum(x['mirror']for x in a),gpu=mean(x['gpu']for x in a),gap=mean(x['gap']for x in a),lag=mean(x['lag']for x in a)))
  m=re.fullmatch('(.+)(ABBA|BAAB)([1-4])',path.name)
  if m:grouping[m[1],m[2]][int(m[3])]=path.name
 out=defaultdict(list)
 for (tag,order),slots in grouping.items():
  if len(slots)!=4:continue
  for k in limits:
   fs=[allseq[slots[j]][k]for j in range(1,5)]
   assert len(set((x['exe'],x['q'],x['lib'],x['p'])for x in fs))==1
   gs={ch:[x for g,x in zip(order,fs)if g==ch]for ch in 'AB'}
   assert all(x['arm']=='A'for x in gs['A'])
   y=gs['B'][0]['arm']; assert gs['B'][1]['arm']==y
   a=fs[0]
   heat=set().union(*(r['heat']for r in fs))
   block=dict(key=tag,order=order,window=k,variant=y,p=a['p'],q=a['q'],exe=a['exe'],rt=a['rt'],fx=a['fx'],is_null=int(y=='A'),thermal=sorted(heat),same_heat=int(len(heat)==1),pending=sum(x['pending']for x in fs))
   for metric in ('fps','gap_95','gap_99','gpu_mean','gpu_med','gpu_95','gpu_99','cpu_mean','lag_95','drawable_95','idle_mean','slowest','allocated','memory','present_init','trial_first'):
    if not all(x.get(metric)!=None for x in fs):continue
    u,v=(mean(x[metric]for x in gs[g])for g in 'AB')
    block[metric+'_A']=u;block[metric+'_X']=v
    sign=1. if metric in ('slowest','fps')else -1.
    block['gain_'+metric]=sign*(v-u)
    out[a['exe'],a['p'],a['q'],k,metric].append((order,y,block['gain_'+metric],block['same_heat']))
   blocks.append(block)
 table=[]
 for (exe,p,q,k,m),arr in out.items():
  for test in set(x[1]for x in arr)-{'A'}:
   for thermal in (0,1):
    def values(which,order):return [x[2]for x in arr if x[0]==order and x[1]==which and (thermal==0 or x[3]==1)]
    sides=[values(arm,order) for arm in (test,'A')for order in ('ABBA','BAAB')]
    if not all(sides):continue
    ab,ba,aa,bb=sides;noise=max(map(abs,aa+bb))
    table.append(dict(variant=test,q=q,p=p,window=k,metric=m,only_single_heat=thermal,n=len(ab)+len(ba),controls=len(aa)+len(bb),avg_gain=(mean(ab)+mean(ba))/2,abba=mean(ab),baab=mean(ba),noise=noise,above=int(min(ab+ba)>noise),exe=exe))
 for path,arr in [('06-live-runs',full),('06-live-windows',stats),('06-live-bins',detail),('06-live-orders',blocks),('06-live-balanced',table)]:
  if arr:save(path+'.csv',arr)
 for row in full:
  print(row['run'],row['n'],round(row['fps'],2),row['slowest'],round(row['worst_t'],3),round(row['gap_95'],2),round(row['gap_99'],2),round(row['lag_95'],2))
if __name__=='__main__':run()
