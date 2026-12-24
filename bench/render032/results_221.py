"""Describe every arm without combining devices, temperatures, qualities, exposure order, stages or repeats.
Standalone. Usage: python3 -B results_221.py <timing-dir> <new-output-dir>
For paired estimates see the pre-registered block assessment, and the separate sensitivity panel here.
"""
import csv, json, math, hashlib, statistics, sys
from pathlib import Path
from collections import defaultdict,Counter
from decimal import Decimal
KEYS='build lock version package model os os_build gpu rt spatial_fx replay p q dimensions library resources content seal_version'.split()
METRICS=('all_fps oldtown_fps oldtown_worst port_city_fps port_fps dome_fps lake_fps east_fps roof_fps away_fps '
'all_worst all_start all_p95_ms all_p99_ms all_longest_ms first60_fps first60_gpu_ms first60_uploads first60_upload_bytes '
'startup_ms first_visible_from_first_submit_ms first_command_ms entry_fps settle_fps steady_fps steady_worst '
'all_gpu_ms all_gpu_p95 all_cpu_ms all_cpu_p95 all_encode_ms all_wait_ms all_uploads all_upload_bytes all_upload_frames all_max_inflight '
'all_max_footprint all_end_footprint process_peak_bytes all_gpu_alloc_peak '
'port_gpu_equal dome_gpu_equal lake_gpu_equal east_gpu_equal roof_gpu_equal away_gpu_equal dome_gpu_trim_upload east_gpu_trim_upload').split()
SCORES='dome_gpu_equal all_fps oldtown_fps east_fps dome_fps all_worst all_p95_ms all_p99_ms all_longest_ms first60_fps all_max_footprint all_cpu_ms first_visible_from_first_submit_ms'.split()
TAIL='all_worst all_p95_ms all_p99_ms all_longest_ms'.split()
ORDERS={'ABBA','BAAB'}
def req(c,d):
 if not c:raise ValueError(d)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def read(p):
 with p.open(newline='',encoding='utf-8')as h:return list(csv.DictReader(h))
def write(p,rs):
 if not rs:return
 with p.open('x',newline='',encoding='utf-8')as h:
  w=csv.DictWriter(h,list(dict.fromkeys(k for r in rs for k in r)),lineterminator='\n')
  w.writeheader();w.writerows(rs)
def fnum(x):
 if x in ('',None):return None
 z=float(x);req(math.isfinite(z),'invalid numerical field')
 return z
def rd(x):return None if x is None else round(x,6)
def mvals(g,k):return [fnum(row[k])for row in g if row[k]!='']
def mean_full(g,k):
 vals=mvals(g,k)
 return statistics.fmean(vals)if len(vals)==len(g) and vals else None
def compare(g,k):
 s=[mean_full([t for t in g if t['letter']==l],k)for l in 'AB']
 better=1 if k.endswith(('_fps','_worst'))else -1
 return s[0],s[1],None if None in s else better*(s[1]-s[0])
def phase(g):
 t=g['stage'];return t if t in ('native','balanced') else 'engineering'
def design(g):
 x=g[0]
 return (phase(x),x['heat_run'],x['power_run'],*(x[k] for k in KEYS))
def summarize(g,kind):
 r=g[0];hd={k:r[k] for k in 'build p q stage heat_run power_run candidate arm library dimensions'.split()}
 hd.update(series=kind,orders='|'.join(dict.fromkeys(v['order']for v in g)),blocks='|'.join(dict.fromkeys(v['block']for v in g)),flights=len(g),
           formal_frames=sum(int(x['all_frames'])for x in g),AAslot_controls=int(r['candidate']=='A'),alarm_flights=sum(t['drift']=='True' for t in g),
           cross_flights=sum(bool(t['cross']) for t in g),ever_45=sum(float(x['oldtown_fps'])>=45 for x in g),
           ever_30=sum(int(x['all_worst'])>=30 for x in g),joint_45_30=sum(float(x['oldtown_fps'])>=45 and int(x['all_worst'])>=30 for x in g),
           worst_begins_first_0_5s=sum(float(x['all_start'])<.5 for x in g),worst_begins_dome=sum(8.60<=float(x['all_start'])<9.60 for x in g))
 for k in METRICS:
  hd[k]=rd(mean_full(g,k))
 for k in ['all_fps','oldtown_fps','dome_fps','east_fps','all_worst','all_start','all_p99_ms','all_longest_ms','process_peak_bytes','all_max_footprint','all_gpu_alloc_peak','first_visible_from_first_submit_ms','dome_gpu_equal']:
  v=mvals(g,k)
  hd[k+'_min']=rd(min(v))if v else None
  hd[k+'_max']=rd(max(v))if v else None
  hd[k+'_valid_n']=len(v)
 hd.update(city_shortfall=rd(45-mean_full(g,'oldtown_fps')),slow_shortfall=rd(30-mean_full(g,'all_worst')),
           slow_worst_shortfall=30-int(hd['all_worst_min']),run_ids='|'.join(x['run']for x in g))
 return hd
def pilot_track(z):
 if z['stage']=='deepen':
  # fDr is a planned fresh order in the second screening phase, regardless of the technical repeat tag.
  return 'replacement'if z['block']=='fBr2'else 'first'
 return 'extra' if z['repeat']else 'first'
def analyse(rs):
 req(len({r['run']for r in rs})==len(rs),'reused flight')
 blocks=defaultdict(list); good={};excluded=[];details=[];curves=[];pools=defaultdict(list);ordinal=[];directions=[]
 for r in rs:
  b=r['block'];blocks[b].append(r)
  req(r['p']in ('0','1')and r['q']in ('1','2') and r['stage']in ('noise','screen','deepen','native','balanced'),'bad group')
  req(r['rt']=='1'and r['replay']=='nora'and r['spatial_fx']==str(2-int(r['q'])),'RT or FX mismatch')
  req(r['arm']==r['origin']==r['selected'] and r['candidate']in ('A','F')and r['arm']==('A'if r['letter']=='A'else r['candidate']),'arm or letter')
  req(r['dimensions']==('1536|1081|2853|2007' if r['q']=='1'else '2853|2007|2853|2007'),'size')
  req(int(r['library'])==(1 if r['q']=='2'else 2+int(r['p']))and r['selector_count']=='1','wrong runtime selection')
  req(r['build']!='221' or (r['content']=='9000037dfb342b05' and r['seal_version']=='2'),'scene')
  req((r['valid_flight']=='True')==(not r['issues'])and (r['usable_block']=='True')==(not r['block_issues']),'flags')
  req(r['order']in ORDERS and 1<=int(r['slot'])<=4 and r['letter']==r['order'][int(r['slot'])-1],'slot')
  for k in ['dome','port','east','lake','roof','away']:
   n=list(map(int,r[k+'_sample_n'].split('|')))
   req(len(n)==10 and min(n)>=0 and (min(n)>0)==bool(r[k+'_gpu_equal']),'bin coverage')
  req(abs(float(r['city_vs_45'])-float(r['oldtown_fps'])+45)<.000002 and int(r['slow_vs_30'])==int(r['all_worst'])-30,'target')
  req(int(r['all_last'])-int(r['all_first'])==int(r['all_worst'])and int(r['first60_frames'])==60,'clock')
  req(0<=float(r['all_start'])<21 and int(r['all_worst'])>=0,'invalid worst')
  if r['usable_block']!='True':
   excluded.append({k:r[k] for k in 'block run p q stage arm slot valid_flight issues block_issues heat_run power_run all_fps oldtown_fps all_worst'.split()})
  details.append({k:r[k]for k in 'block slot letter run build p q stage order candidate arm heat_run power_run drift cross pre post meter_heat_changed valid_flight issues grouped usable_block block_issues city_vs_45 slow_vs_30 frames_path'.split()+METRICS})
 signatures={}
 for tag,g in blocks.items():
  g.sort(key=lambda x:int(x['slot']));r=g[0]
  req(len({x['slot'] for x in g})==len(g),'duplicate slot')
  for k in [*KEYS,'start','stage','candidate','block_issues','order','drift','grouped','repeat','trial_plan','usable_block','block_sha']:
   req(len({x[k]for x in g})==1,'mixed '+k)
  if r['grouped']=='False':
   req(r['usable_block']=='False','partial used');continue
  req(len(g)==4 and r['drift'] in ['True','False'] and ''.join(x['letter']for x in g)==r['order'],'incomplete '+tag)
  if r['usable_block']!='True':continue
  for x in g:
   req(not x['issues']and x['heat_run']==r['heat']and x['power_run']==r['power'] and not any('|'in x[k]for k in ['heat_run','power_run']) and x['missing_callbacks']=='0','invalid condition')
   sig=(x['lock'],x['arm'],x['p'],x['q'])
   req(signatures.setdefault(sig,(x['lib_sha'],x['seal']))==(x['lib_sha'],x['seal']),'same arm drift')
  good[tag]=g
  for a in dict.fromkeys(v['arm']for v in g):
   arm=[x for x in g if x['arm']==a]
   kind=pilot_track(r)
   pools[(design(g),r['stage'],r['candidate'],a,kind)].extend(arm)
   ordinal.append(summarize(arm,kind))
 for (_,stage,cand,arm,wave),g in pools.items():
  curves.append(summarize(g,wave))
 for name,g in good.items():
  x=g[0];controls=[k for k,a in good.items() if a[0]['candidate']=='A'and design(g)==design(a)]
  for scope in ['first','including-repeats','no-warnings']:
   c=[q for q in controls if scope=='including-repeats'or(scope=='first'and not good[q][0]['repeat']) or (scope=='no-warnings'and good[q][0]['drift']=='False')]
   if scope=='first'and len(c)>2:raise ValueError('unexpected duplicate first control')
   for k in SCORES:
    a,b,v=compare(g,k)
    active=[(name0,compare(good[name0],k)[2])for name0 in c]
    complete=[(name0,u)for name0,u in active if u!=None]
    ok={good[tag][0]['order']for tag,_ in complete}==ORDERS
    n=max(abs(z)for _,z in complete)if ok else None
    t=max(.5,.03*a,n) if k=='dome_gpu_equal'and n is not None and a!=None and v!=None else None
    item=dict(block=name,p=x['p'],q=x['q'],stage=x['stage'],build=x['build'],order=x['order'],candidate=x['candidate'],heat=x['heat_run'],power=x['power_run'],repeat=x['repeat'],alarms=x['drift'],
     scope=scope,metric=k,slot_A=rd(a),slot_B=rd(b),gain=rd(v),matched='|'.join(c),complete_AA='|'.join(tg for tg,_ in complete),
     N=rd(n),T=rd(t),over_noise=None if v==None or n==None else v>n,adverse=None if v==None or n==None else v< -n,
     net=rd(v-t) if t!=None and x['candidate']!='A'else None,
     target_complete=all(r['dome_gpu_equal']!=''for r in g),no_alarm_set=bool(ok and x['drift']=='False'and all(good[tag][0]['drift']=='False'for tag,z in complete)))
    directions.append(item)
 return dict(takes=details,exclusions=excluded,by_group=ordinal,by_exposure=curves,sensitivity=directions)
def main(src,dest):
 root=Path(src);idx=json.loads((root/'run-audit.json').read_text());pth=root/'runs.csv'
 req(sha(pth)==idx['hashes']['runs.csv'],'bad timing receipt')
 rs=read(pth);req(len(rs)==idx['acquired'],'count')
 req(dict(Counter(x['p']for x in rs if x['valid_flight']=='True'))==idx['sealed_valid'],'counted')
 out=analyse(rs)
 dest=Path(dest);dest.mkdir()
 for name,table in out.items():write(dest/(name+'.csv'),table)
 a=[x for x in out['sensitivity']if x['metric']=='dome_gpu_equal'and x['scope']=='first' and x['candidate']=='F']
 for t in a:print(t['block'],t['p'],t['gain'],t['N'],t['T'],t['net'])
 summary=dict(runs=sha(pth),source=sha(Path(__file__)),retained=len(rs),valid=idx['sealed_valid'],budget=idx['budget_charged'],usable=sum(r['usable_block']=='True'for r in rs),outputs={r.name:sha(r)for r in dest.glob('*.csv')})
 (dest/'results.json').write_text(json.dumps(summary,indent=2))
if __name__=='__main__':main(*sys.argv[1:])
