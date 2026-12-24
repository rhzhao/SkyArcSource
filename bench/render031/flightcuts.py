"""Validate A-route interval statistics independently of the bench HUD.
Physical presentation times only. Do not join disjoint intervals.
The transition from A1 to A2 has no -2s lead-in, unlike A5 to A6.
"""
import itertools, math, csv, sys
from statistics import mean,median
from data31 import *
from display31 import slowest
from energy import psamples
def load(root):
 m=json.loads((root/'pace/pace.json').read_text())
 assert m['write_errors']==0 and not m['interrupted'] and 'nora' not in m['args']
 cap=int(m['cap_fps']); assert cap in [0,40,45,48]
 valid=[]
 with (root/'pace/flight.csv').open() as a,(root/'pace/pace.csv').open() as b:
  prev=None
  for n,(x,y) in enumerate(itertools.zip_longest(csv.DictReader(a),csv.DictReader(b)),1):
   assert x and y and int(y['serial'])==n
   i=(int(x['id'])-1)%14+1;p=(int(x['id'])-1)//14
   assert x['status']=='4' and x['interrupted']=='0'and x['rt']=='1' and x['weather']=='0'
   assert (x['w'],x['h'],x['out_w'],x['out_h'],x['quality'],x['fx']) in [('1536','1081','2853','2007','1','1'),('2853','2007','2853','2007','2','0')]
   assert int(x['period'])==p and int(x['city'])==int(i in [2,3,4,5,6,7,12,13])
   limited=cap>0 and x['city']=='0'
   assert int(y['cap_fps'])==cap and limited==bool(int(y['capped']))
   assert abs(1000/(cap if limited else 60)-float(y['target_ms']))<.001
   ts=float(x['present_s']); mt=float(y['frame_media_s']); t=float(x['t'])
   assert abs(ts-float(y['present_s']))<=5.1e-7 and (ts>0 or t<0) and float(y['gpu_end_s'])>float(y['gpu_start_s'])
   # A delayed first window film can have no presentation at startup.
   if ts<=0:
    assert t<0
    continue
   dt=1000*(ts-prev['s']) if prev else None
   assert ts>=float(y['gpu_start_s'])-.005 and mt<=ts
   assert not prev or dt>0
   r=dict(n=n,id=x['id'],leg=i,period=p,lap=int(y['lap']),group=max(i,5),t=t,s=ts,mt=mt,
          city=int(x['city']),ms=dt,heat=x['thermal'],limited=int(limited),
          gpu=(float(y['gpu_end_s'])-float(y['gpu_start_s']))*1e3,
          wait=float(x['drawable_ms']),enc=float(x['encode_ms']),cpu=float(x['cpu_ms']),
          lag=float(y['input_proxy_ms']) if y['input_proxy_ms'] else None,
          event=float(y['input_event_ms'])if y['input_event_ms']else None,
          request_ms=1e3*(mt-prev['mt']) if prev else None,ms_target=float(y['target_ms']),
          memory=int(y['footprint_bytes'])/2**20,low=int(x['low_power']),stream=int(x['streaming']))
   valid.append(r);prev=r
  assert n==int((root/'checked').read_text())
 return dict(run=root.name,cap=cap,q=int(x['quality']),long=int(float(m['run_s'])>=1199),n_input=n,missing_preroll=n-len(valid)),valid
def metric(head,parts):
 g=[x for x in parts if len(x)>1]
 if not g:return None
 frames=[r for s in g for r in s]
 duration=sum(s[-1]['s']-s[0]['s'] for s in g)
 n=len(frames)
 z=dict(head,n=n,sections=len(g),duration_s=duration,fps=(n-len(g))/duration,
        heat=rates(r['heat'] for r in frames),stream=sum(r['stream']for r in frames),capped=sum(r['limited']for r in frames),
        lp=sum(r['low']for r in frames),rss_peak_mib=max(r['memory']for r in frames))
 slow=[]
 for rows in g:
  w,stamp=slowest([r['s']for r in rows])
  if stamp is not None:
   r=next(r for r in rows if r['s']==stamp)
   slow.append((w,r['n'],r['lap'],r['id'],r['t']))
 if slow:
  z.update(dict(zip(['slowest_1s','start_row','worst_lap','worst_id','worst_t'],min(slow))))
 for key in ['ms','gpu','lag','event','request_ms','enc','wait','cpu']:
  vals=[r[key]for r in frames if r[key]!=None];z.update(calc(vals,key))
  if key=='event':z['n_events']=len(vals)
 return z
def audit(path):
 h,rows=load(path);table=defaultdict(list);jumps=[];complete=[]
 for x,y in zip(rows,rows[1:]):
  if not x['city'] and y['city']:
   assert not y['limited'] and abs(y['ms_target']-1000/60)<.001
   jumps.append(dict(h,lap=y['lap'],period=y['period'],prev=x['id'],id=y['id'],first_t=y['t'],
                   previous_target_ms=x['ms_target'],target_ms=y['ms_target'],request_gap_ms=y['request_ms'],
                   display_gap_ms=y['ms'],lag_ms=y['lag'],thermal=y['heat'],last_limited=int(x['limited'])))
 for (lap,p,group),it in itertools.groupby(rows,lambda r:(r['lap'],r['period'],r['group'])):
  f=list(it)
  formal=[r for r in f if r['t']>=0]
  if not formal:continue
  t0=formal[0]['mt']-formal[0]['t']
  for r in formal:r['cut']=r['mt']-t0
  for segment,lo,hi in [('entry',0,.2),('upto500ms',.2,.5),('steady',.5,999),('formal',0,999)]:
   pr=[r for r in formal if lo<=r['cut']<hi]
   if not pr:continue
   table[p,'all',segment].append(pr)
   for cat,chunk in itertools.groupby(pr,lambda r:'city' if r['city'] else 'shock' if r['leg']==14 else 'other'):
    span=list(chunk)
    table[p,cat,segment].append(span)
    if cat=='city':table['all',cat,segment].append(span)
  for obj in [f,formal]:
   kind='all' if obj is f else 'formal'
   for id,wr in itertools.groupby(obj,lambda r:r['id']):
    fr=list(wr)
    if len(fr)>1:complete.append(metric(dict(h,lap=lap,period=p,id=id,category='city' if fr[0]['city'] else 'light',part=kind),[fr]))
 out=[metric(dict(h,period=p,category=c,part=t),parts) for (p,c,t),parts in table.items()]
 one=metric(dict(h,period='all',category='all',part='inc-preroll'),[rows]);pg=path.parent/(path.name+'-power.csv')
 if pg.exists():one.update(psamples(pg,rows[0]['mt'],rows[-1]['s']))
 out.append(one)
 return [r for r in out if r],complete,jumps
if __name__=='__main__':
 dst=[[],[],[]]
 for p in sorted((D/'display').glob('*/checked')):
  if 'nora' in json.loads((p.parent/'pace/pace.json').read_text())['args']:continue
  t=audit(p.parent)
  for a,b in zip(dst,t):a.extend(b)
  for z in t[0]:
   if z['period']=='all' and z['part']in ['formal','inc-preroll']:
    print(z['run'],z['category'],z['n'],round(z['fps'],3),z.get('slowest_1s'),round(z['ms_95'],3),round(z['ms_99'],3),z.get('mac_w_mean'))
 for key,rows in zip(('group','samples','release'),dst):
  if rows:save('06-route-'+key+'.csv',rows)
