"""Independently re-read sealed USB receipts; preserve ungrouped flights and exact raw event clocks."""
from aggregate import verify,summarize,receipt,lab,flat,tick,measured,release,same_device
from timed import valid_count
from common import *
import shutil
from collections import Counter,defaultdict
def describe(cfg,r,d,slot):
 row=dict(block=cfg['block'],build=cfg['build'],stage=cfg['stage'],p=cfg['period'],q=cfg['quality'],order=cfg['order'],candidate=cfg['arm'],
  start=cfg['start'],repeat=cfg['repeat'],heat=flat(r['heat']),power=flat(r['power']),block_issues='INCOMPLETE',slot=slot,
  letter=cfg['order'][slot-1],arm=r['arm'],run=r['run'],valid_flight=not r['issues'],issues=flat(r['issues']),heat_run=flat(r['heat']),
  power_run=flat(r['power']),lock=r['lock'],library=r['library'],origin=r['library_origin'],lib_sha=r['library_sha256'],resources=r['resources'],
  model=r['device'],os=r['os'],gpu=r['gpu_label'],dimensions=flat(r['size']),frames=r['frames'],startup_ms=r['startup_ms'],
  process_peak_bytes=r['process_peak_bytes'],missing_callbacks=r['missing_callbacks'],city_vs_45=r['city45'],slow_vs_30=r['worst30'],
  receipt=r['receipt'],raw=str(d/'data'))
 for key,fields in r['summary'].items():
  for k,v in fields.items():row[key+'_'+k]=v
 for key,fields in r['gpu'].items():
  row[key+'_gpu_equal']=fields['equal_ms'];row[key+'_gpu_trim_upload']=r['exclude_near_upload'][key]['equal_ms']
  row[key+'_sample_n']=flat(fields['counts']);row[key+'_medians_ms']=flat(fields['medians'])
 return row
def catalog():
 roots=sorted((f.parent for f in D.glob('frames/b*/timed/*/plan.json')),key=lambda d:load(d/'plan.json')['start'])
 blocks=[verify(d)for d in roots if(d/'verified.json').is_file()]
 require(all(x['finished']<y['plan']['start'] for x,y in zip(blocks,blocks[1:])),'overlap')
 rs,thresholds,display,worst=summarize(blocks)
 fail=[];unsealed=[]
 for d in roots:
  cfg=load(d/'plan.json');b=cfg['build'];tag=cfg['block']
  if(d/'verified.json').is_file():continue
  require(not (d/'block.json').exists(),'unverified result '+tag)
  paths=sorted(d.glob('*/run.json'))
  if tag=='noise1r':
   hist=load(D/'reviews/measure/noise1r-partial.json')
   require(len(paths)==3 and str(d)==hist['source'] and not(d/'post.json').exists(),'unexpected partial')
  submitted=[]
  for i,f in enumerate(paths,1):
   z=f.parent;x=load(f);rid=x['run']
   require(x['build']==b and x['period']==cfg['period'] and x['assignment']==dict(plan=sha(d/'plan.json'),at=i,slot=cfg['order'][i-1]),'partial data assignment')
   submitted.append(rid)
   if not (z/'complete.json').exists():
    unsealed.append(dict(block=tag,run=rid,slot=i,build=b,p=cfg['period'],path=z,reason='unsealed take, retained outside comparisons'))
    continue
   receipt(z,b);lab(z,b,x)
   r=measured(z)
   if tag=='noise1r':require(r==hist['whole'][i-1],'archived flight changed')
   rs.append(describe(cfg,r,z,i))
   worst.extend(dict(run=rid,window_open_tick=r['summary']['all'].get('start_tick'),**v)for v in r['worst_rows'])
  fail.append(dict(block=tag,build=b,period=cfg['period'],raw=d,rows=len(paths),runs=flat(submitted),reason=hist['cause']if tag=='noise1r'else 'incomplete, no four-slot comparison'))
 rs.sort(key=lambda r:(r['start'],r['slot']))
 require(len(rs)==len(set(z['run']for z in rs)),'duplicates')
 require(all(valid_count(p)<=68 for p in [0,1]),'budget')
 for p in (0,1):
  n=sum(x['p']==p and x['valid_flight']for x in rs)
  charge=valid_count(p)
  require(n<=charge and charge-n<=sum(z['p']==p for z in unsealed)+sum(z['p']==p and not z['valid_flight']and z['block_issues']=='INCOMPLETE'for z in rs),'budget disagreement')
 return rs,thresholds,display,worst,fail,unsealed
def export(dest):
 rs,tests,display,worst,partials,unsealed=catalog()
 require(rs and not dest.exists(),'fresh archive required')
 dest.mkdir(parents=True)
 index=[];count=Counter();clock=0
 for x in rs:
  d=Path(x['raw']).parent;b=x['build'];tag=x['block'];rid=x['run']
  c=receipt(d,b);m=load(d/'run.json');meta=load(d/'data/nora219.json')
  verified=lab(d,b,m);before=load(d/'before.json')
  require(c['run']==rid and sha(d/'complete.json')==x['receipt'] and sha(d.parent/'plan.json')==m['assignment']['plan'],'changed receipt')
  locked=release(b)[0]
  require(x['arm']==m['arm']==verified['actual'] and x['lib_sha']==m['library_sha256'],'library')
  destdir=dest/'frames'/rid
  destdir.mkdir(parents=True)
  files={}
  for name in ('flight.csv','nora.csv','route218.csv','nora219.json'):
   path=d/'data'/name
   files[name]=sha(path)
   require(c['hashes']['data/'+name]==files[name],'clock hash')
   shutil.copyfile(path,destdir/name)
   require(sha(destdir/name)==files[name],'copy error')
  for name in ('run.json','metrics.json','complete.json'):
   shutil.copyfile(d/name,destdir/name)
   require(sha(d/name)==sha(destdir/name),'take metadata')
  raw0=rows(destdir/'flight.csv');raw1=rows(destdir/'nora.csv')
  require(len(raw0)==len(raw1)==len(rows(destdir/'route218.csv'))==x['frames'] and tick(raw1[0]['submit_s'])>clock,'row count/order')
  clock=max(tick(v['gpu_end_s'])for v in raw0)
  positive=next((i for i,z in enumerate(raw0)if tick(z['present_s'])>0),None)
  require(positive is not None,'no visible frames')
  real=raw0[positive];flight_id=dict(version=version(b),package=locked['tag'],os_build=before['osBuild'],transport=before['transport'],selector_count=meta['selectors'],
  selected=verified['actual'],content=verified.get('content',''),seal=verified['seal'],seal_version=verified.get('seal_version',1),
  argv_sha256=digest(json.dumps(m['args'],separators=(',',':')).encode()),trial_plan=m['assignment']['plan'],
  pre_submit=raw1[0]['submit_s'],formal_start=next(z['present_s']for z in raw0 if tick(z['t'])>=0),first_visible_serial=positive+1,first_visible=real['present_s'],
  first_visible_from_first_submit_ms=(tick(real['present_s'])-tick(raw1[0]['submit_s']))/1e5,
  first_command_ms=(tick(raw0[0]['gpu_end_s'])-tick(raw0[0]['gpu_start_s']))/1e5,
  grouped=x['block_issues']!='INCOMPLETE',usable_block=not x['block_issues'],rt=1,spatial_fx=int(x['q']==1),replay='nora',frames_path='frames/'+rid)
  x.update(flight_id)
  index.append(dict(run=rid,build=b,block=tag,period=x['p'],q=x['q'],files='frames/'+rid,rows=len(raw0),**files,receipt=x['receipt']))
  count[x['p']]+=int(x['valid_flight'])
 for name,values in [('runs',rs),('group-signals',tests),('display',display),('slowest-second',worst),('frame-index',index),('incomplete',partials),('rejected',unsealed)]:
  if values:output(dest/(name+'.csv'),values)
 body=dict(at=now(),acquired=len(rs),sealed_valid=dict(count),budget_charged={str(p):valid_count(p)for p in (0,1)},methods={k:sha(K/k)for k in ['aggregate.py','verify_run.py','timed.py','score.py','package_runs.py']},rows=sum(z['rows']for z in index),calls=sum(z['missing_callbacks']for z in rs),hashes=tree(dest))
 put(dest/'run-audit.json',body)
 print(dest,len(rs),count,body['rows'],body['calls'],len(partials),len(unsealed))
if __name__=='__main__':export(R/'timing' if sys.argv[1]=='final' else D/'rolls'/slug(sys.argv[1]))
