"""Read the raw samples behind both drift flags, aligned to each timed four-flight block.
No iPhone calls, corrections or re-selection. Preserve incomplete blocks as such.
"""
from common import *
from aggregate import verify,replay_probe,flat
from collections import Counter
import statistics as st
import math
def flag(a,b):return abs(b-a)>max(.05,.2*a)
def probe(b,t,side):
 tag='control-'+t+'-'+side
 d=D/'frames'/f'b{b}'/'meter'/tag
 meta=replay_probe(tag,b)
 c=load(d/'data/checks.json');data=rows(d/'data/meter.csv')
 require(not c.get('drift_incomplete') and c['valid']==48 and len(c['tests'])==len(data)==12 and not c.get('dvfs_guard',False),'nonstandard quick '+tag)
 require(len(c['samples'])==133 and all(x['errors']==0 and math.isfinite(x['gpu_ms']) and x['gpu_ms']>=0 for x in c['samples']),'sample payload '+tag)
 by={}
 for j,(name,a,row) in enumerate(zip(meta['tests'],c['tests'],data)):
  require(name==a['test']==row['test'] and a['valid']==4 and a['checks']==4,'mislabeled '+tag)
  z=[x for x in c['samples']if x['block']==name and x['role']in ('sample','before','after')]
  require([x['role'] for x in z]==['before']*3+['sample']*4+['after']*3 and all(x['test']==(name if x['valid']else 'writes') for x in z),'sequence '+tag)
  vals=[x['gpu_ms']for x in z]
  lo,hi=st.median(vals[:3]),st.median(vals[-3:])
  mid,p95=st.median(vals[3:7]),max(vals[3:7])
  for label,v in [('control_before_ms',lo),('control_after_ms',hi),('gpu_median_ms',mid),('gpu_p95_ms',p95)]:
   require(abs(a[label]-v)<1e-8 and abs(float(row[label])-v)<1e-8,'raw timing '+tag+name+label)
  require(not a['control_skipped'] and not a['drift_incomplete'] and flag(lo,hi)==a['control_drift'],'internal sign')
  require(a['drift']==(name in meta['internal_drift']) and a['drift']==(a['control_drift'] or a['thermal_drift'] or a.get('run_thermal_drift',False)),'internal mismatch')
  x=dict(rank=j+1,median_ms=meta['tests'][name],p95_ms=p95,thermal0=a['thermal0'],thermal1=a['thermal1'],
     before_ms=lo,after_ms=hi,control_delta_ms=hi-lo,control_limit_ms=max(.05,.2*lo),control_changed=a['control_drift'],
     thermal_changed=a['thermal_drift']or a.get('run_thermal_drift',False),internal=a['drift'],hits=a['hits'],peak_bytes=a['peak_bytes'])
  by[name]=x
 return by,dict(run=c['run'],internal=flat(meta['internal_drift']),side=side,app_drift=c['drift'],reasons=flat(c.get('drift_reasons',[])),first=meta['first'],last=meta['last'],
     valid=c['valid'],commands=c['completed'],samples=len(c['samples']),errors=c['errors'],receipt=meta['receipt'],path=str(d/'data'))
def analyze(tags=()):
 summary=[];pairs=[];sources=[];pending=[];timeline=[]
 for file in sorted(D.glob('frames/b*/timed/*/plan.json'),key=lambda x:load(x)['start']):
  cfg=load(file);b=cfg['build'];tag=cfg['block'];path=file.parent
  if tags and tag not in tags:continue
  base={k:cfg[k] for k in ('block','build','stage','period','quality','arm','order','repeat','start')}
  if not (path/'verified.json').is_file():
   pending.append(dict(**base,flights=len(list(path.glob('*/run.json'))),pre=(path/'pre.json').is_file(),post=(path/'post.json').is_file(),reason='incomplete or unsealed'))
   continue
  a=verify(path);lookup=[]
  for side in ('pre','post'):
   names,s=probe(b,tag,side)
   require(s['receipt']==a[{'pre':'before','post':'after'}[side]]['receipt'],'probe hash')
   sources.append(dict(**base,**s));lookup.append(names)
  left,right=lookup;require(list(left)==list(right),'order')
  cross=[];pre=[];post=[]
  for k in left:
   v,w=left[k]['median_ms'],right[k]['median_ms'];n=flag(v,w)
   if n:cross.append(k)
   if left[k]['internal']:pre.append(k)
   if right[k]['internal']:post.append(k)
   pairs.append(dict(**base,test=k,diff_ms=w-v,limit_ms=max(.05,.2*v),cross=n,**{side+'_'+name:y for side,ls in zip(('pre','post'),lookup)for name,y in ls[k].items()}))
  require(set(cross)==set(a['cross_drift']) and bool(cross or pre or post or a['meter_heat_changed'])==a['meter_drift'],'flags')
  row=dict(**base,flight_issues=flat(a['issues']),heat=flat(a['heat']),power=flat(a['power']),any_warning=a['meter_drift'],heat_warning=a['meter_heat_changed'],cross_count=len(cross),cross=flat(cross),pre=flat(pre),post=flat(post),
    internal_only=bool(pre or post) and not(a['meter_heat_changed']or cross),digest=a['digest'])
  summary.append(row)
 require(not tags or {x['block'] for x in summary}==set(tags),'tag missing')
 return dict(blocks=summary,comparisons=pairs,probes=sources,partial=pending)
def main(tag,names):
 t=analyze(names)
 dest=R/'meter/timed' if tag=='final'else D/'rolls'/slug(tag)
 dest.mkdir()
 for key,vals in t.items():
  if vals:output(dest/(key+'.csv'),vals)
 put(dest/'audit.json',dict(created=now(),tool=sha(Path(__file__)),files=tree(dest),counts={k:len(x)for k,x in t.items()}))
 print(len(t['blocks']),len(t['comparisons']),Counter(x['build'] for x in t['blocks']if x['any_warning']))
 for x in t['blocks'][-9:]:print(x['block'],x['flight_issues']or'-',x['heat'],x['power'],x['heat_warning'],x['cross_count'],x['pre']or'-',x['post']or'-')
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
