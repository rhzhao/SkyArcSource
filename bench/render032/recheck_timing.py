"""Recheck a Duo timing delivery without importing its scorer. Standard library only.
Usage: python3 -B recheck_timing.py path/to/timing
Optional --emit DIRECTORY stores a new audit. No device or network access.
"""
import argparse,csv,hashlib,json,re,statistics,math,zlib
from pathlib import Path
from decimal import Decimal
from collections import Counter,defaultdict
HZ=100000000
def insist(ok,label):
 if not ok:raise ValueError(label)
def read(p):
 with p.open(encoding='utf-8',newline='')as f:return list(csv.DictReader(f))
def data(p):return json.loads(p.read_text(encoding='utf-8'))
def hashfile(p):
 insist(p.is_file()and not p.is_symlink(),'missing or linked '+str(p))
 h=hashlib.sha256()
 with p.open('rb')as f:
  for chunk in iter(lambda:f.read(1<<18),b''):h.update(chunk)
 return h.hexdigest()
def clock(v):
 t=Decimal(v)*HZ
 insist(t.is_finite()and t%1==0,'clock is not in 10 ns units')
 return int(t)
def near(z,v,eps=1.1e-5):
 return bool(z!=''and v is not None and abs(float(z)-v)<=eps)
def check_window(run,key,group):
 n=len(group)
 insist(n==int(run[key+'_frames']),key+' frame count')
 if n<2:
  insist(run.get(key+'_fps','')=='',key+' fabricated rate')
  return
 ts=[x['display']for x in group]
 fps=(n-1)*HZ/(ts[-1]-ts[0])
 diffs=sorted(b-a for a,b in zip(ts,ts[1:]))
 insist(near(run[key+'_fps'],fps,1e-8)and diffs[0]>0,key+' rate')
 for frac in (95,99,100):
  lower,r=divmod((len(diffs)-1)*frac,100)
  v=((100-r)*diffs[lower]+r*diffs[min(lower+1,n-2)])/10000000
  insist(near(run[key+('_longest_ms'if frac==100 else f'_p{frac}_ms')],v,5.1e-6),key+' percentile '+str(frac))
 if key!='all':return
 for metric in ('gpu','cpu','encode','wait','scheduled','residency','overlap'):
  v=sorted(x[metric]for x in group)
  i,d=divmod((n-1)*95,100)
  p95=((100-d)*v[i]+d*v[min(i+1,n-1)])/100
  insist(near(run['all_'+metric+'_ms'],statistics.median(v),5.1e-7)and near(run['all_'+metric+'_p95'],p95,5.1e-6),'telemetry '+metric)
 # End is inclusive, first frame at the open boundary is excluded.
 right=0;lowest=None
 for left in range(n):
  end=ts[left]+HZ
  if end>ts[-1]:break
  while right<n and ts[right]<=end:right+=1
  if lowest is None or right-left-1<lowest[0]:lowest=(right-left-1,left,right)
 insist(lowest is not None,'no complete one-second interval')
 count,i,j=lowest
 insist((count,group[i]['serial'],group[j-1]['serial'],ts[i])==tuple(int(run['all_'+k])for k in ('worst','first','last','start_tick')),'slow interval mismatch')
 insist(clock(run['all_start'])==group[i]['t'] and clock(run['all_end'])==group[j-1]['t'],'slow interval route mismatch')
 return group[i+1:j]
def per_run(root,run,index,slow):
 rid=run['run'];b=int(run['build']);p=int(run['p']);q=int(run['q']);arm=run['arm']
 insist(re.fullmatch('[a-zA-Z0-9-]+',rid)and run['frames_path']==index['files']=='frames/'+rid,'run path')
 d=root/index['files']
 insist(index['run']==rid and run['block']==index['block']and not d.is_symlink(),'run reference')
 insist(hashfile(d/'complete.json')==run['receipt']==index['receipt'],'receipt')
 cert=data(d/'complete.json');info=data(d/'run.json');m=data(d/'nora219.json');lab=m['lab']
 for name in ['run.json','metrics.json','flight.csv','nora.csv','route218.csv','nora219.json']:
  k=name if name in ['run.json','metrics.json']else 'data/'+name
  h=hashfile(d/name)
  insist(cert['hashes'][k]==h and (k==name or index[name]==h),'bad input '+name)
 insist(cert['run']==info['run']==m['run']==rid and info['build']==b==int(m['build'])and arm==info['arm']==lab['requested']==lab['actual']==run['selected'],'run identity')
 insist(m['mode']==info['mode']=='nora' and not m['interrupted']and m['selectors']==1 and p in (0,1)and q in (1,2)and arm in ('A','F'),'not a timed flight')
 insist((p,q)==(m['period'],m['quality'])==(info['period'],info['quality']),'wrong mode')
 insist(info['args']==['--quality',str(q),'--duo','nora','--run',rid,'--only-period',str(p),'--experiment219',arm],'unexpected option')
 insist(info['assignment']=={'plan':run['trial_plan'],'at':int(run['slot']),'slot':run['order'][int(run['slot'])-1]}and run['lock']==info['lock'],'plan')
 insist(run['rt']=='1'and run['spatial_fx']==str(2-q) and run['selector_count']=='1' and run['replay']=='nora' and run['dimensions']==('1536|1081|2853|2007' if q==1 else '2853|2007|2853|2007'),'declared settings')
 insist((str(b),str(p),str(q))==(index['build'],index['period'],index['q']),'index settings')
 source=lab['libs']['hardware'if q==2 else ('daylight','clear_dusk')[p]]
 insist(source['origin']==arm and source['loaded']and not source['note'] and not lab['partial'] and source['sha256']==run['lib_sha']==info['library_sha256']and run['resources']==lab['resources'],'active library')
 if b>=221:insist(lab['content']==run['content']=='9000037dfb342b05'and lab['seal_version']==2,'content')
 metrics=data(d/'metrics.json')
 for k in ('run','build','mode','period','quality','rows','model','os','gpu'):
  value=metrics['device' if k=='model' else k]
  insist(str(m[k])==str(value),'metadata '+k)
 for field in ['model','gpu','os']:
  insist(m[field]==run[field],'device '+field)
 insist(str(source['id'])==run['library'] and lab['seal']==run['seal'] and run['origin']==arm and run['transport']=='wired','library or transport')
 insist('rt=true rt_render=true requested=true active=true' in lab['rt'] and lab['rt']==metrics['rt_caps'],'ray capability')
 insist(float(m['startup_ms'])==float(run['startup_ms']) and m['process_peak_bytes']==int(run['process_peak_bytes']),'startup')
 for f in ('flight.csv','nora.csv','route218.csv'):
  insist(format(zlib.crc32((d/f).read_bytes()),'08x')==m['files_crc32'][f],'device CRC '+f)
 fl,ns,rt=(read(d/name)for name in ('flight.csv','nora.csv','route218.csv'))
 insist(len(fl)==len(ns)==len(rt)==int(index['rows'])==int(run['frames'])==m['rows'],'source row count')
 form=[];last=lead=0;heat=set();power=set();serial_clocks=[];start=0;gpu_prev=0;gpu_done=0;first_screen=None;low=set()
 for i,(f,n,r)in enumerate(zip(fl,ns,rt),1):
  t=clock(f['t']);submit=clock(n['submit_s']);s=clock(f['gpu_start_s']);e=clock(f['gpu_end_s']);u=clock(f['present_s'])
  insist(i==int(r['serial'])==int(n['serial'])and f['t']==n['t']and f['id']==n['id']and n['aircraft']=='Arc07' and n['shot']=='0'and int(f['quality'])==q and int(f['period'])==p,'timeline')
  insist(n['uploads']==r['uploads']and r['charged']==n['charged_bytes']and r['planar']==n['planar']and r['hidden_sea']=='0','mixed upload or mirror data')
  insist(f['rt']=='1' and f['fx']==str(int(q==1))and f['weather']=='0'and [int(f[k])for k in ('w','h','out_w','out_h')]==([2853,2007]*2 if q==2 else [1536,1081,2853,2007]),'size or feature')
  insist(r['resources']==run['resources']and r['library_sha256']==source['sha256'] and r['actual']==r['requested']==r['arm']==arm and int(r['library'])==source['id'],'pipeline switch')
  insist(0<submit<=s<e and n['present_seen']=='1'and f['interrupted']=='0' and f['status']=='4','command')
  if not u:insist(not last and t<0,'zero display timestamp outside leading preroll');lead+=1
  else:insist(u>last and (u>=e or t<0),'non-monotone or premature display');last=u
  if i==1:
   start=submit
   insist(clock(run['pre_submit'])==start and near(run['first_command_ms'],(e-s)/1e5),'start')
  if u and first_screen is None:first_screen=u
  insist(s>gpu_prev,'non-monotone GPU start')
  gpu_prev=s;overlap=max(0,gpu_done-s);gpu_done=max(gpu_done,e)
  low.add(int(f['low_power']))
  if t>=0:
   insist(t<21*HZ and abs(float(n['throttle'])-.57)<.005 and float(n['gear'])==0,'official pose')
   form.append(dict(serial=i,t=t,display=u,gpu=(e-s)/100000,upload=int(n['uploads']),foot=int(n['footprint_bytes']),mem=int(f['allocated_bytes']),
                    inflight=int(n['in_flight']),charged=int(n['charged_bytes']),planar=int(n['planar']),cpu=float(f['cpu_ms']),encode=float(f['encode_ms']),
                    wait=float(f['drawable_ms']),scheduled=(s-submit)/1e5,residency=(u-submit)/1e5,overlap=overlap/1e5))
  serial_clocks.append(t)
  heat.add(int(f['thermal']));power.add(int(n['battery_state']))
 insist(all(a<b for a,b in zip(serial_clocks,serial_clocks[1:])) and serial_clocks[0]==-2*HZ and form,'clock gaps')
 insist(lead+1==int(run['first_visible_serial'])and int(run['missing_callbacks'])==0,'preroll prefix')
 insist(len(fl)-len(form)==int(run['preroll_frames'])and max(z['foot']for z in form)==int(run['all_max_footprint'])and max(z['mem']for z in form)==int(run['all_gpu_alloc_peak']),'memory')
 insist(sum(x['upload']for x in form)==int(run['all_uploads']),'uploads')
 insist(sum(x['charged']for x in form)==int(run['all_upload_bytes'])and sum(x['planar']for x in form)==int(run['all_planar'])and max(x['inflight']for x in form)==int(run['all_max_inflight']),'submission totals')
 insist(0<=form[0]['t']<=HZ//5 and form[-1]['t']>=208*HZ//10 and clock(run['formal_start'])==form[0]['display'],'truncated flight')
 insist(clock(run['first_visible'])==first_screen and near(run['first_visible_from_first_submit_ms'],(first_screen-start)/1e5),'first display')
 heat.add(m['end_thermal']);power.add(m['end_battery_state']);low.add(m['end_low_power'])
 insist(sorted(heat)==metrics['thermal'] and sorted(power)==metrics['battery'] and '|'.join(map(str,sorted(heat)))==run['heat_run'] and '|'.join(map(str,sorted(power)))==run['power_run'],'thermal/power list')
 insist(run['valid_flight']in ['True','False'] and (run['valid_flight']=='True')==(run['issues']=='') and (run['usable_block']=='True')==(run['block_issues']=='') and (run['grouped']=='True')==(run['block_issues']!='INCOMPLETE'),'exclusion flags')
 if run['valid_flight']=='True':
  insist(low=={0} and not metrics['exclude'],'excluded sample used')
  insist(len(heat)==len(power)==1 and max(heat)<3 and run['issues']=='','invalid heat or power')
 win=check_window(run,'all',form)
 insist([(z['serial'],z['display'])for z in win]==[(int(z['serial']),int(z['show']))for z in slow] and all(z['window_open_tick']==run['all_start_tick']for z in slow),'wrong slow second rows')
 check_window(run,'first60',form[:60])
 for key,start_cs,end_cs in [('entry',0,20),('settle',20,50),('steady',50,2100),('oldtown',737,960),('port_city',618,960)]:
  check_window(run,key,[x for x in form if start_cs*10**6<=x['t']<end_cs*10**6])
 missing=[]
 for name,centi in [('port',618),('dome',860),('lake',1430),('east',1630),('roof',1780),('away',1960)]:
  offset=centi*1000000;g=[x for x in form if offset<=x['t']<offset+HZ];check_window(run,name,g)
  buckets=[[]for _ in range(10)]
  for x in g:buckets[(x['t']-offset)//10000000].append(x['gpu'])
  counts=list(map(len,buckets))
  insist('|'.join(map(str,counts))==run[name+'_sample_n'],'bin counts')
  z=run[name+'_gpu_equal']
  if 0 in counts:
   insist(z=='','filled missing bin')
   missing.append(name)
  else:insist(near(z,statistics.median(map(statistics.median,buckets)),1e-6),'bin equalization')
 return dict(run=rid,start=start,end=last,frames=len(fl),formal=len(form),worst=len(win),zero_prefix=lead,absent=missing)
def main(root):
 audit=data(root/'run-audit.json')
 for f,h in audit['hashes'].items():
  insist((root/f).resolve().is_relative_to(root.resolve())and hashfile(root/f)==h,'archive drift in '+f)
 cat=read(root/'runs.csv');idx=read(root/'frame-index.csv');slow=defaultdict(list)
 for x in read(root/'slowest-second.csv'):slow[x['run']].append(x)
 insist(len(cat)==len(idx)==len(slow)==audit['acquired']==len({r['run']for r in cat}),'manifest count')
 prev=0;all_items=[];charge=Counter();series=defaultdict(list)
 for r,i in zip(cat,idx):
  try:record=per_run(root,r,i,slow[r['run']])
  except Exception as e:raise ValueError(r['run']+' '+str(e)) from e
  insist(record['start']>prev,'reused or overlapping samples');prev=record['end'];all_items.append(record)
  charge[r['p']]+=int(r['valid_flight']=='True')
  series[r['block']].append(r)
 for tag,ex in series.items():
  insist(all(len({t[k]for t in ex})==1 for k in ('stage','candidate','order','trial_plan','grouped','block_sha','block_issues','drift','usable_block','heat','power','lock','q','p','build')),'group consistency')
  insist([int(r['slot'])for r in ex]==list(range(1,len(ex)+1)) and (len(ex)==4 or all(r['block_issues']=='INCOMPLETE'for r in ex)),'wrong group '+tag)
  for r in ex:
   insist(r['order'] in ('ABBA','BAAB') and r['letter']==r['order'][int(r['slot'])-1] and r['arm']==('A' if r['order'][int(r['slot'])-1]=='A' else r['candidate']),'bad arm')
   if r['usable_block']=='True':
    insist(r['valid_flight']=='True' and r['heat']==r['heat_run'] and r['power']==r['power_run'],'invalid flight included')
    insist(all(r[x]==ex[0][x]for x in ('build','stage','p','q','order','candidate','trial_plan','heat_run','power_run','lock','resources','dimensions','model','os','gpu')),'unmatched conditions')
 total=sum(r['frames']for r in all_items)
 insist(charge==audit['sealed_valid'] and all(charge[p]<=int(audit['budget_charged'][p])<=68 for p in ('0','1')) and total==audit['rows'],'budget or row count')
 return dict(source=hashfile(root/'run-audit.json'),flights=len(cat),valid=dict(charge),frames=total,formal=sum(r['formal']for r in all_items),worst_members=sum(r['worst']for r in all_items),initial_zero=sum(r['zero_prefix']for r in all_items),missing_bins=dict(Counter(k for r in all_items for k in r['absent'])),records=all_items)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('timing',type=Path);parser.add_argument('--emit',type=Path)
 opts=parser.parse_args()
 result=main(opts.timing)
 print({k:v for k,v in result.items()if k!='records'})
 if opts.emit:
  opts.emit.mkdir(parents=True)
  with (opts.emit/'clock-audit.json').open('x') as fp:json.dump(result,fp,indent=2)
