"""One serial physical Duo. No uninstall, signing, preferences, or device-wide file access."""
from common import *
import argparse,contextlib,shutil,traceback
def device(b,record):
 r=SCOPE/f'build-{b}'/'receipt.json'
 m=load(r)
 require(m['build']==b and m['verified']and m['bundle']==BUNDLE,'receipt')
 p=D/'packages'/slug(m['tag'])/'proof'
 require(m['attest']==sha(p/'valid.json') and sha(Path(m['installation'])/'after.json')==m['after'],'broken install chain')
 proof=load(p/'valid.json')
 return confirm(b,record),p,proof
def appcode(p,file):
 path=p/'src/platform/Apple'/file
 ref=(p.parent.parent.parent/'work'/('mix-'+p.parent.name)/'src.sha256')
 require(sha(ref)==load(p/'valid.json')['source'],'invalid manifest')
 want=next(v.split('  ')[0] for v in ref.read_text().splitlines() if v.endswith('  platform/Apple/'+file))
 require(sha(path)==want,'changed host adapter')
 return runpy.run_path(str(path))
@contextlib.contextmanager
def launch(dev,log,args,limit=180):
 argv=['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','--console','--timeout',str(limit+10),BUNDLE,'--']+args
 with log.open('xb')as f:
  p=subprocess.Popen(argv,stdout=f,stderr=subprocess.STDOUT)
  try:
   deadline=time.monotonic()+limit
   def wait(regex):
    while time.monotonic()<deadline:
     raw=log.read_text(errors='replace')
     if re.search(regex,raw,re.M):return raw
     if p.poll()!=None or any(x in raw for x in ['Duo meter rejected','Duo save error','Duo photo error','Duo meter recovery rejected','panicked at','Duo219 stale','V3 INVALID','GP219 error','Duo done rows=0 interrupted=true']):
      raise RuntimeError('launch/instrumentation interrupted. Inspect '+str(log))
     time.sleep(.35)
    raise TimeoutError('no '+regex+' in '+str(log))
   yield wait
  finally:
   if p.poll()==None:
    p.terminate()
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:p.kill();p.wait()
def export(dev,label,dest):
 require(not dest.exists()and re.fullmatch(r'[a-zA-Z0-9-]{1,48}',label),'invalid run name')
 proc=subprocess.run(['xcrun','devicectl','device','copy','from','--device',dev,
 '--domain-type','appDataContainer','--domain-identifier',BUNDLE,
 '--source',f'Documents/SkyTrials/{label}','--destination',dest,'--timeout','220','--quiet'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=230)
 require(proc.returncode==0 and dest.is_dir(),'copy failed')
def display_id(dev):
 x=tool('device','info','displays','--device',dev)
 displays=[r for r in x['displays'] if r['active'] and r['backlightState']=='activeOn' and sorted(r['bounds'][1])==[2007,2853] and r['type']==dict(integrated={})]
 require(len(displays)==1,'active internal Duo display changed')
 return str(displays[0]['uniqueId'])
def capture(dev,dest):
 require(not dest.exists(),'exists')
 subprocess.run(['xcrun','devicectl','device','capture','screenshot','--device',dev,'--display-unique-id',display_id(dev),'--destination',dest,'--quiet','--timeout','16'],check=True,timeout=24,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 require(dest.read_bytes()[:8]==b'\x89PNG\r\n\x1a\n','bad screenshot')
def meter(b,mode,id,recover=False,period=1,owned=False):
 require(mode in ['menu','quick','cancel','fail','full'] and not (recover and mode=='menu') and period in (0,1),'bad measurement')
 with contextlib.nullcontext() if owned else exclusive():
  gate(400)
  d=D/'frames'/f'b{b}'/'meter'/slug(id)
  d.mkdir(parents=True)
  pair,p,m=device(b,d/'before.json')
  dev=pair[0]; label=f'B{b}-{mode}-'+stamp()
  args=['--duo','meter','--meter',mode,'--run',label,'--quality','1','--only-period',str(period)]
  if recover:args+=['--meter-recover','nora']
  put(d/'run.json',dict(run=label,start=now(),mode=mode,build=b,period=period,arm='A',recover=recover,lock=sha(p/'valid.json'),args=args))
  print(now(),label,mode,id,flush=True)
  try:
   with launch(dev,d/'launch.log',args,300 if mode=='full' else 150) as wait:
    if mode=='menu':
     wait(r'^Duo meter menu ready presented=([1-9][.0-9]*) .*worker=false')
     capture(dev,d/'01-Meter.png')
     print('menu screenshot',str(d/'01-Meter.png'))
    else:
     raw=wait('^Duo meter done run='+label+' ')
     terminal=next(t for t in raw.splitlines() if t.startswith('Duo meter done run='+label+' '))
     print(terminal[:340],flush=True)
     require('exported=true' in terminal,'meter save failed')
     if recover and 'completed=0 ' not in terminal:
      wait(r'^Duo done rows=[1-9][0-9]* interrupted=false|^Duo meter recovery rejected')
     export(dev,label,d/'data')
     if recover:
      dest=d/'recovered';dest.mkdir()
      shutil.copyfile(d/'launch.log',dest/'launch.log')
      nora_meta(dest,b,'nora',period,1,'A',label+'-nora',m,True)
      export(dev,label+'-nora',dest/'data')
     if mode in ('quick','full') and not recover and not owned and 'status=passed' in terminal:
      time.sleep(.5);capture(dev,d/('02-Quick.png' if mode=='quick' else '03-Full.png'))
   require(confirm(b,d/'after.json')==pair,'device changed')
   if mode!='menu':
    result=appcode(p,'duo-meter-export.py')['validate'](d/'data',label,b,mode)
    put(d/'result.json',result)
    info=load(d/'data/device.json')
    require(info['library_sha256']==m['meter'],'different meter')
    print(info['gpu'],info['model'],info['os'],info['thermal0'],info['thermal1'],result['valid'],result['expected'],flush=True)
    if max(info['thermal0'],info['thermal1'])>=3:temperature([{'thermal':3}],label)
    require(result['expected'],'unexpected result')
    if recover:validate_nora(dest,p)
  finally:park(b,d)
  put(d/'complete.json',dict(at=now(),run=label,hashes=tree(d)))
  print('meter ok',mode,now(),flush=True)
def source_sha(m,q,period,arm):
 lib='hardware' if q==2 else ('daylight','clear_dusk','daylight','night')[period]
 if arm in ('A','VS','V','VO'):return m['libs']['A1'][lib]
 ref=m['libs']['bench219'][arm+'/'+lib]
 require(ref['state']=='accept','nonexistent experiment '+arm+'/'+lib)
 return ref['sha256']
def nora_meta(dest,b,mode,period,q,arm,label,m,recovery=False,**extra):
 path=SCOPE/'resources.json'
 meta=dict(build=b,mode=mode,period=period,ids=['01','02','03','04','05'],weather=0,model='Arc07',run=label,start=time.time(),quality=q,arm=arm,
 recovery=recovery,library_sha256=extra.get("plane_sha") or source_sha(m,q,period,arm),resources=load(path)['resources'] if path.exists() else None,**extra)
 put(dest/'run.json',meta)
def validate_nora(dest,p):
 label=load(dest/'run.json')['run']
 heat=temperature(rows(dest/'data/flight.csv'),label)
 validate=appcode(p,'duo-nora.py')['validate']
 mt=validate(dest)
 if mt['build']>=220:
  end=load(dest/'data/nora219.json')['end_thermal']
  heat=sorted(set(heat+[end]))
  if end>=3:temperature([dict(thermal=end)],label)
 require(mt['gpu']=='Apple A20 Pro GPU' and mt['device']=='iPhone19,4' and mt['thermal']==heat,'GPU/thermal mismatched')
 path=SCOPE/'resources.json'
 if not path.exists():
  require(mt['arm']=='A','first sample must be A')
  put(path,dict(at=now(),run=label,resources=mt['resources'],src=sha(dest/'data/nora219.json')))
 require(mt['resources']==load(path)['resources'],'resource change')
 put(dest/'metrics.json',mt)
 put(dest/'complete.json',dict(at=now(),run=label,hashes=tree(dest)))
 second=validate(dest)
 if 'motion219' in mt:
  require(mt['motion219']['receipt_checked'] is False and second['motion219']['receipt_checked'] is True,'motion receipt transition')
  expect={**mt,'motion219':{**mt['motion219'],'receipt_checked':True}}
  require(second==expect and validate(dest)==second,'post-receipt motion differs')
 else:require(second==mt,'second validation differs')
 print(label,mt['arm'],mt['mode'],mt['rows'],'heat',heat,'power',mt['battery'],'missing',mt['missing_callbacks'],'peak',round(mt['process_peak_bytes']/2**20,2),'MiB',flush=True)
 return mt
