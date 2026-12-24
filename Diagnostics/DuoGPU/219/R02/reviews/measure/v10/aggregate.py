"""Independent receipt and score replay for sealed Duo groups. Never launches or changes a test."""
from common import *
from verify_run import release, lab, receipt, same_device
from score import measured, SLOTS, PRIMARY, delta, tick, HZ, quantile
from timed import explain
import statistics as st, math, argparse
from collections import defaultdict
def replay_probe(tag,b):
 d=D/'frames'/f'b{b}'/'meter'/slug(tag)
 v=receipt(d,b);data=d/'data'
 check=load(data/'checks.json');result=load(d/'result.json')
 a=rows(data/'meter.csv');dev=load(data/'device.json')
 require(v['run']==check['run']==dev['run']==result['run'] and
         check['mode']==result['mode']=='quick' and str(b)==str(check['build'])==str(dev['build']),'control identity')
 require(result['expected'] and result['status']==check['status']=='passed' and int(result['valid'])==sum(int(s['valid']) for s in a)>0 and not result['errors'],'invalid bench')
 require(not check['cancelled'] and not check['errors'] and not check['injected'] and check['submitted']==check['completed'] and check['recovery_safe'] and check['retired'] and not check['resources']['live'],'control lifetime')
 require(all(int(r['valid'])>0 and r['run']==check['run'] and int(r['errors'])==0 and int(r['missed_timestamps'])==0 for r in a) and len({r['test'] for r in a})==len(a),'unreported meter error')
 require(check['seal_after']==check['seal_before']==dev['app_libraries']['seal'],'control seal')
 return dict(tag=tag,receipt=sha(d/'complete.json'),tests={v['test']:float(v['gpu_median_ms']) for v in a},internal_drift=[v['test'] for v in a if v['drift']=='true'],first=int(a[0]['thermal0']),last=int(a[-1]['thermal1']),seal=check['seal_after'])
def verify(path):
 cfg=load(path/'plan.json');b=cfg['build'];tag=cfg['block'];old=load(path/'block.json');log=load(path/'verified.json')
 require(path==D/'frames'/f'b{b}'/'timed'/tag and cfg==old['plan'] and sha(path/'plan.json')==log['plan'] and sha(path/'block.json')==log['digest'] and sha(path/'after.json')==log['final'],'sealed result')
 require(same_device(path/'before.json',b)==same_device(path/'after.json',b),'group hardware')
 require(sha(SCOPE/'authorization.txt')==cfg['authorisation'] and sha(D/'baseline/hypotheses.md')==cfg['hypotheses'],'precommitment')
 rc,pr=release(b);require(cfg['lock']==rc['attest'],'wrong lock')
 if cfg['arm']!='A':
  approve=D/cfg['approval']
  require(sha(approve)==cfg['photo_gate'] and load(approve)['approved'] and load(approve)['lock']==cfg['lock'],'photo approval')
 old_score=cfg['tools']['score.py']==sha(D/'baseline/score-v1.py')
 for tool,h in cfg['tools'].items():
  sources=[K/tool,D/'baseline'/(tool[:-3]+'-v1.py')]+list((D/'reviews/measure').glob('v*/'+tool))
  require(any(t.is_file() and sha(t)==h for t in sources),'missing immutable tool: '+tool)
 require(cfg['cases']==[cfg['arm'] if a=='B' else 'A' for a in cfg['order']] and len(old['records'])==4,'design')
 pre,post=[replay_probe('control-'+tag+'-'+s,b)for s in ('pre','post')]
 require(pre==load(path/'pre.json') and post==load(path/'post.json'),'probe assignment')
 require(load(path/'park.json')['arguments']==[] and load(path/'park.json')['same_usb'],'return to original')
 records=[];ex=[];clock=0
 for i,r in enumerate(old['records'],1):
  arm=cfg['cases'][i-1]
  here=path/f"{i:02}-{arm}-d{cfg['period']}q{cfg['quality']}"
  require(here==D/r['relative'] and r==load(here/'score.json'),'slot')
  v=receipt(here,b,False);run=load(here/'run.json')
  names={'run.json','metrics.json','data/flight.csv','data/nora.csv','data/nora219.json','data/route218.csv','launch.log'}
  require(names<=set(v['hashes']) and v['run']==run['run']==r['run'],'evidence fields')
  require(run['assignment']==dict(plan=log['plan'],at=i,slot=cfg['order'][i-1]) and run['arm']==arm and
          run['args']==['--quality',str(cfg['quality']),'--duo','nora','--run',r['run'],'--only-period',str(cfg['period']),'--experiment219',arm],'timing exposure')
  info=lab(here,b,run)
  result=measured(here)
  require(not old_score or cfg['stage']=='noise','unknown legacy score')
  if old_score:
   require(dict(result,issues=r['issues'])==r and (r['issues']==result['issues'] or set(r['issues'])-set(result['issues'])=={'timestamp missing'}),'legacy mismatch')
  else:require(result==r,'score replay')
  f=rows(here/'data/flight.csv');t=rows(here/'data/nora.csv')
  require(tick(t[0]['submit_s'])>clock,'sequence overlap')
  clock=tick(f[-1]['present_s'])
  first=next(j for j,x in enumerate(f) if tick(x['present_s'])>0)
  bad=[j for j,x in enumerate(f) if tick(x['present_s'])<=0]
  require(all((tick(x['present_s'])==-HZ)==(y['present_seen']=='0') for x,y in zip(f,t)),'callback')
  require(all(tick(x['t'])<0 and t[j]['present_seen']=='1' and tick(x['present_s'])==0 for j,x in enumerate(f[:first])) or result['issues'],'preroll non-present')
  require(bad==list(range(first)) or result['issues'],'missing formal timestamp')
  require(r['receipt']==log['runs'][i-1],'run receipt')
  require(all(x['weather']=='0' and x['interrupted']=='0' and x['status']=='4' and x['mist_test']=='0' for x in f),'weather or mode')
  ex.append(dict(first_present_at_serial=first+1,lead_no_display=len(bad),pre_roll_missing_callback=sum(int(x['present_seen'])==0 and tick(y['t'])<0 for x,y in zip(t,f)),
    first_display_ms=(tick(f[first]['present_s'])-tick(t[0]['submit_s']))/1.e5,first_display_s=f[first]['present_s'],arrival_gpu_s=f[0]['gpu_start_s'],
    first_submitted_s=t[0]['submit_s'],first_frame_gpu_ms=r['first']['gpu'],seal=info['seal'],clock_v1_notes='|'.join(r['issues'])if old_score else ''))
  records.append(result)
 revised=explain(records,cfg,pre,post)
 for k in old:
  if k in ('finished','records','issues'):continue
  require(revised[k]==old[k],'aggregate mismatch '+k)
 expected=explain(old['records'],cfg,pre,post)
 require(expected['issues']==old['issues'],'original flags')
 revised.update(extras=ex,finished=old['finished'],digest=log['digest'],orig_issues=old['issues'])
 return revised
def flat(a):
 return '|'.join(map(str,a))
def by_design(block):
 x=block['plan'];r=block['records'][0]
 return (x['lock'],x['period'],x['quality'],x['stage'] if x['stage'] in ('balanced','native') else 'pilot',tuple(block['heat']),tuple(block['power']),r['resources'],r['library'],r['device'],r['os'],tuple(r['size']))
def control_blocks(a,blocks,clean=False):
 return [z for z in blocks if z['plan']['arm']=='A' and not z['issues'] and by_design(a)==by_design(z) and (not clean or not z['meter_drift'])]
def bound(controls,extract):
 groups=[(x['plan']['order'],extract(x)) for x in controls]
 take=[(o,r) for o,r in groups if r is not None]
 return max(abs(v) for o,v in take) if {o for o,v in take}=={'ABBA','BAAB'} else None
def fmt(x):return '' if x is None else round(x,6)
def summarize(blocks):
 run_table=[];grid=[];noise=[];worst=[];seen=set()
 for a in blocks:
  plan=a['plan'];arm=plan['arm'];controls=control_blocks(a,blocks)
  info=dict(block=plan['block'],build=plan['build'],stage=plan['stage'],p=plan['period'],q=plan['quality'],order=plan['order'],candidate=arm,
            start=plan['start'],finish=a['finished'],repeat=plan['repeat'],heat=flat(a['heat']),power=flat(a['power']),block_issues=flat(a['issues']),drift=a['meter_drift'],cross=flat(a['cross_drift']),
            pre=flat(a['before']['internal_drift']),post=flat(a['after']['internal_drift']),meter_heat_changed=a['meter_heat_changed'],block_sha=a['digest'])
  for i,(r,extra) in enumerate(zip(a['records'],a['extras']),1):
   require(r['run'] not in seen,'duplicate');seen.add(r['run'])
   row=dict(info,slot=i,letter=plan['order'][i-1],arm=r['arm'],run=r['run'],valid_flight=not r['issues'],issues=flat(r['issues']),heat_run=flat(r['heat']),
    power_run=flat(r['power']),lock=r['lock'],library=r['library'],origin=r['library_origin'],lib_sha=r['library_sha256'],resources=r['resources'],model=r['device'],os=r['os'],
    gpu=r['gpu_label'],dimensions=flat(r['size']),frames=r['frames'],startup_ms=r['startup_ms'],process_peak_bytes=r['process_peak_bytes'],
    missing_callbacks=r['missing_callbacks'],city_vs_45=fmt(r['city45']),slow_vs_30=r['worst30'],receipt=r['receipt'],raw=str(D/r['relative']/'data'),**extra)
   for key,x in r['summary'].items():
    for name,value in x.items():row[key+'_'+name]=value
   for key in SLOTS:
    row[key+'_gpu_equal']=r['gpu'][key]['equal_ms'];row[key+'_gpu_trim_upload']=r['exclude_near_upload'][key]['equal_ms']
    row[key+'_sample_n']=flat(r['gpu'][key]['counts']);row[key+'_medians_ms']=flat(r['gpu'][key]['medians'])
   run_table.append(row)
   worst.extend(dict(run=r['run'],window_open_tick=r['summary']['all'].get('start_tick'),**x)for x in r['worst_rows'])
  for key,stat in a['results'].items():
   n=bound(controls,lambda z:z['results'][key]['delta']); nc=bound(control_blocks(a,blocks,True),lambda z:z['results'][key]['delta'])
   d=stat['delta'];base=stat['A'];th=max(.5,.03*base,n) if base is not None and n is not None else None
   net=d-th if d is not None and th is not None and not a['issues'] and arm!='A' else None
   grid.append(dict(info,window=key,primary=key==PRIMARY.get(arm),ms=flat(stat['ms']),mean_A=fmt(base),delta_ms=fmt(d),
                    controls=flat(x['plan']['block'] for x in controls),N=fmt(n),N_no_warning=fmt(nc),T=fmt(th),net=fmt(net),over_T=net>0 if net is not None else None,
                    missing_bins=any(r['gpu'][key]['equal_ms'] is None for r in a['records'])))
  for field,x in a['experience'].items():
   n=bound(controls,lambda z:z['experience'][field]['gain']);g=x['gain']
   noise.append(dict(info,field=field,values=flat(x['values']),gain=fmt(g),N=fmt(n),beyond_aa=g>n if arm!='A' and g is not None and n is not None and not a['issues'] else None))
 return run_table,grid,noise,worst
def export(tag):
 dest=D/'rolls'/slug(tag)
 allx=[verify(path.parent) for path in sorted(D.glob('frames/b*/timed/*/verified.json'))]
 allx.sort(key=lambda v:v['plan']['start'])
 run_table,grid,noise,worst=summarize(allx)
 require(all(sum(x['valid_flight'] and x['p']==period for x in run_table)<=68 for period in [0,1]),'budget')
 for a,b in zip(allx,allx[1:]):require(a['finished']<b['plan']['start'],'overlapping blocks')
 dest.mkdir()
 for name,items in [('runs',run_table),('thresholds',grid),('experience',noise),('worst',worst)]:output(dest/(name+'.csv'),items)
 put(dest/'verify.json',dict(at=now(),algorithms={k:sha(K/k)for k in ('score.py','aggregate.py','verify_run.py','timed.py')},blocks=[(x['plan']['block'],x['digest'])for x in allx],results=tree(dest)))
 for p in [1,0]:
  group=[z for z in run_table if z['p']==p]
  if group:print('p',p,'runs',len(group),'valid',sum(z['valid_flight'] for z in group),'all,old,east,worst',*[round(st.mean(z[k] for z in group),3) for k in ('all_fps','oldtown_fps','east_fps','all_worst')])
 for x in grid:
  if x['primary']:print(x['block'],x['window'],x['delta_ms'],x['N'],x['T'],x['net'],x['block_issues'],x['drift'])
 print(dest)
if __name__=='__main__':export(sys.argv[1])
