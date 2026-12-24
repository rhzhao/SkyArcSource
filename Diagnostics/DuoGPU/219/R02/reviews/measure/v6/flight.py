"""One attended invocation, single pinned USB phone. No background queue."""
from phone import *
def validate_fixed(dest,p,m):
 a=load(dest/'run.json'); label=a['run'];data=dest/'data';arm=a['arm'];period=a['period'];q=a['quality']
 helper=appcode(p,'duo-flight.py')
 total=helper['validate'](data,'photos',a['ids'],None,False,0)
 path=SCOPE/'resources.json'
 require(path.is_file(),'resources unchecked')
 resources=load(path)['resources']
 heat=temperature(rows(data/'flight.csv'),label)
 trace=rows(data/'route218.csv')
 require(len(trace)==total,'counter count')
 for n,(f,r) in enumerate(zip(rows(data/'flight.csv'),trace),1):
  require([int(f[k]) for k in ('w','h','out_w','out_h')]==[1536,1081,2853,2007],'fixed dims')
  require(int(r['serial'])==n and r['arm']==r['requested']==r['actual']==arm and r['resources']==resources,'mixed fixed run')
  require(r['hidden_sea']=='0' and r['planar'] in ('1','0'),'SEA changed')
  if period<2:require(int(r['library'])==2+period and r['library_sha256']==(a.get('plane_sha') or source_sha(m,q,period,arm)),'library wrong')
  else:
   lib=int(r['library'])
   require(lib in ((1,2) if period==2 else (1,4)) and r['library_sha256'] in m['libs']['A1'].values() and arm=='A','non-day library unidentified')
  require(r['library_origin']==('A' if arm in ('VS','VO','V') else arm),'shader fallback')
 log=(dest/'launch.log').read_text(errors='replace')
 require('rt_render=true' in log and 'Apple A20 Pro GPU' in log and 'rt=true' in log,'rt not active')
 mt=dict(run=label,build=a['build'],period=period,quality=q,arm=arm,ids=a['ids'],rows=total,thermal=heat,resources=resources,libs=sorted(set(r['library'] for r in trace)))
 put(dest/'metrics.json',mt)
 put(dest/'complete.json',dict(at=now(),run=label,hashes=tree(dest)))
 print(label,arm,'photos',total,'heat',heat,'libs',mt['libs'],flush=True)
 return mt
def acquire(d,b,pair,proof,m,arm,period,q,mode,shot=None,east=False,blind=False,assignment=None,video=False,motion=None,plane=None):
 gate(320)
 fixed=mode=='photos'
 require(not video or (mode=='nora-photos' and arm not in ('GP','VO') and not east),'recording is diagnostic-only')
 require((period in (0,1) or (fixed and shot in (32,35,46,49) and arm=='A')) and q in (1,2) and (q==1 or not fixed),'period/q')
 require(arm in ('A','VS','VO','V','G','GS','F','FS','F2','GP') and (not blind or arm=='A'),'arm')
 require(mode in ('photos','nora-photos','nora-stages','nora') and (mode!='nora' or (assignment and arm not in ('VO','GP'))),'mode')
 require((not shot or fixed) and (not east or (arm=='GP' and mode=='nora-photos')),'flags')
 require(arm!='VO' or mode=='nora-stages','observe only')
 quarantine=SCOPE/f'no-skip-{b}.json'
 if quarantine.exists():require(arm not in load(quarantine)['blocked'],'candidate quarantined')
 for record in SCOPE.glob(f'reject-{b}-*.json'):
  require(arm not in load(record)['blocked'],'quarantined '+arm)
 if arm=='V':
  allowance=load(SCOPE/f'v-allowed-{b}-{period}-{q}.json')
  require((allowance['build'],allowance['period'],allowance['q'],allowance['lock'])==(b,period,q,sha(proof/'valid.json')) and allowance['evidence'] and all(sha(D/k)==h for k,h in allowance['evidence'].items()),'V proof changed')
  if mode=='nora':
   plan=load(d.parent/'plan.json')
   require(assignment['plan']==sha(d.parent/'plan.json') and plan['cases'][assignment['at']-1]=='V' and plan['arm']=='V','V assignment not bound to series')
   proofpath=SCOPE/f"photo-gate-{b}-V-{period}-{q}-{plan['stage']}.json"
   require(sha(proofpath)==plan['photo_gate'] and load(proofpath)['approved'],'V timing not approved')
  else:require(mode in ('photos','nora-photos'),'V photos only before screen')
 if mode=='nora':require(datetime.datetime.fromisoformat(now()).timestamp()>=datetime.datetime.fromisoformat(load(D/'T0.json')['T0']).timestamp()+5400,'not time yet')
 d.mkdir()
 label=f'B{b}-{arm}{q}{period}-'+stamp();dev=pair[0]
 args=['--quality',str(q),'--duo',mode,'--run',label,'--only-period',str(period)]
 if not blind:args+=['--experiment219',arm]
 if shot:args+=['--only-shot',str(shot)]
 if east:args+=['--gp219-east-window']
 if arm=='VO':args+=['--v3-proof']
 if motion:
  lo,hi=map(int,motion.split('-'))
  require(b>=220 and mode=='nora-photos' and arm not in ('GP','VO') and not video and 0<=lo<=hi<630 and hi-lo<32,'motion must be contiguous, diagnostic and bounded')
  args+=['--motion219',motion]
 if plane:
  require(b>=220 and mode in ('nora-photos','photos') and arm=='GP' and plane in ('A-E','A-C','G-E','G-C'),'plane')
  mix=load(D/'work'/('mix-'+proof.parent.name)/'mix.json')
  gc=mix['args'].get('gc3')
  hashes=Path(mix['patches']['G3']['path'])/('gc3.json' if gc else 'gi.json')
  if gc:require(sha(hashes)==mix['patches']['G3']['gc3.json']=='0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a','wrong GC3 manifest')
  else:require(mix['args']['gi'] and sha(hashes)=='67406e9268279472ba5ea6cf12cab04763502311b99ccee8fc6ed6b19a28bab0','wrong plane manifest')
  plane_sha=load(hashes)[plane][str(1 if q==2 else period+2)]
  args+=['--gp219-plane',plane]
 require(pair==confirm(b,d/'before.json'),'connection change')
 ext=dict(args=args,assignment=assignment,lock=sha(proof/'valid.json'),blind=blind,video=video,motion=motion,plane=plane,plane_sha=plane_sha if plane else None)
 if motion and b>=221:ext['motion219']=motion
 if fixed:
  ids=appcode(proof,'duo-flight.py')['expected']('photos',period,shot)
  require(len(ids)>0,'empty list')
  put(d/'run.json',dict(run=label,start=time.time(),mode=mode,build=b,period=period,quality=q,arm=arm,ids=ids,model='Arc07',weather=0,**ext))
 else:nora_meta(d,b,mode,period,q,arm,label,m,False,**ext)
 print(now(),label,mode,d.name,flush=True)
 with launch(dev,d/'launch.log',args,220) as wait:
  if video:
   from film import record
   record(dev,d,wait,arm,period)
  raw=wait(r'^Duo done rows=\d+ interrupted=(true|false)')
  require(re.search(r'^Duo done rows=[1-9]\d* interrupted=false',raw,re.M),'interruption')
  export(dev,label,d/'data')
 require(pair==confirm(b,d/'after.json'),'device change')
 if fixed:mt=validate_fixed(d,proof,m)
 else:mt=validate_nora(d,proof)
 if arm=='VO':
  mix=load(D/'work'/('mix-'+proof.parent.name)/'mix.json')
  check=runpy.run_path(str(Path(mix['patches']['V3']['path'])/'verify.py'))['verify']
  result=check(d,i2=proof/'src/platform/Apple/duo-nora.py') if b>=220 else check(d)
  put(d/'vo-verdict.json',result)
  print('VO',str(result)[:250],flush=True)
 if motion:
  mix=load(D/'work'/('mix-'+proof.parent.name)/'mix.json')
  module=Path(mix['patches']['I2']['path'])/'motion/check.py'
  put(d/'motion-verdict.json',runpy.run_path(str(module))['inspect'](d/'data',motion))
 return mt
def batch(b,group,cases,category='images'):
 with exclusive():
  d=D/'frames'/f'b{b}'/slug(category)/slug(group)
  d.mkdir(parents=True)
  pair,p,m=device(b,d/'before.json')
  put(d/'plan.json',dict(at=now(),build=b,cases=cases,sha=sha(p/'valid.json')))
  try:
   for i,case in enumerate(cases,1):
    dest=d/f"{i:02}-{case['arm']}-d{case['period']}q{case['q']}"
    mt=acquire(dest,b,pair,p,m,**case)
  finally:park(b,d)
  put(d/'finished.json',dict(at=now(),runs=[sha(r) for r in sorted(d.glob('*/complete.json'))]))
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('build',type=int);parser.add_argument('group');parser.add_argument('mode',choices=['photos','nora-stages','nora-photos']);parser.add_argument('cases',nargs='+',help='A:1:1[:shot] arm:period:quality')
 parser.add_argument('--east',action='store_true');parser.add_argument('--default',action='store_true')
 parser.add_argument('--clip',action='store_true')
 parser.add_argument('--motion')
 parser.add_argument('--plane')
 opts=parser.parse_args();cases=[]
 for text in opts.cases:
  arm,period,q,*nums=text.split(':')
  require(len(nums)<=1,'fields')
  cases.append(dict(arm=arm,period=int(period),q=int(q),mode=opts.mode,shot=int(nums[0]) if nums else None,east=opts.east,blind=opts.default,video=opts.clip,motion=opts.motion,plane=opts.plane))
 batch(opts.build,opts.group,cases)
