"""Reconcile the installed build, on-device exports, recovered flight and original screenshots."""
from verify_run import *
from phone import appcode
from score import measured
import shutil,struct
SHOTS=[('entry1','01-Meter.png'),('quick1','02-Quick.png'),('full1','03-Full.png')]
CASES=[('entry1','menu'),('quick1','quick'),('full1','full'),('fail1','fail'),('cancel1','cancel')]
def evaluate():
 d=D/'frames/b221/meter'
 install,proof=release(221)
 root=D/'packages'/install['tag']/'proof'
 read=appcode(root,'duo-meter-export.py')['validate']
 report=[]
 pins={}
 for ident,mode in CASES:
  src=d/ident
  s=receipt(src,221)
  v=load(src/'run.json'); log=(src/'launch.log').read_text()
  require(v['mode']==mode and v['lock']==install['attest'] and v['run']==s['run'] and v['recover']==(mode=='cancel'),'session selection')
  require(load(src/'park.json')['arguments']==[] and load(src/'park.json')['same_usb'],'missing return')
  pins[ident]=sha(src/'complete.json')
  if mode=='menu':
   require(re.search(r'^Duo meter menu ready presented=[1-9][.0-9]* .*worker=false',log,re.M),'menu not ready')
   continue
  result=read(src/'data',s['run'],221,mode)
  require(result==load(src/'result.json') and result['expected'],'export audit')
  info=load(src/'data/device.json')
  ck=load(src/'data/checks.json')
  require(info['library_sha256']==proof['meter'] and info['rt'] and info['gpu']=='Apple A20 Pro GPU' and info['model']=='iPhone19,4','device')
  require(ck['retired'] and ck['recovery_safe'] and ck['resources']['live']==ck['live']==0 and ck['completed']==ck['submitted'] and ck['seal_before']==ck['seal_after'],'lifetime')
  require(ck['metadata_stable'] and not ck['backgrounded'] and not ck['metal_error'] and not ck['missing_callback'],'failure')
  require(ck['injected']==(mode=='fail') and ck['errors']==int(mode=='fail') and ck['cancelled']==(mode=='cancel'),'incorrect negative control')
  table=rows(src/'data/meter.csv')
  tests=[r for r in table if r['test'].startswith(('any','closest','narrow'))]
  if mode in ('quick','full'):
   require(len(tests)==(3 if mode=='quick' else 6) and all(r['n']=='262144' and r['hits']=='131072'and r['errors']=='0'for r in tests),'RT count')
  recovered=0
  if mode=='cancel':
   target=src/'recovered'
   a=measured(target)
   meta=load(target/'metrics.json')
   require(meta['run']==s['run']+'-nora' and meta['seal']==ck['recovery_seal']['seal'][1] and meta['content']==ck['recovery_seal']['content']=='9000037dfb342b05','changed recovery')
   require(meta['recovery'] and meta['missing_callbacks']==0 and a['issues']==['meter recovery'] and meta['arm']=='A' and meta['actual']=='A','invalid recovery')
   require('Duo meter recovery nora run='+meta['run']+' meter_active=false' in log,'recovery handoff')
   recovered=meta['rows']
  report.append(dict(session=ident,**{k:result[k] for k in ('run','mode','status','expected','valid','errors','drift','submitted','completed','reason')},
       **{k:info[k] for k in ('version','build','model','os','gpu','thermal0','thermal1','rt','compile_ms','setup_ms','warmup_ms','initial_bytes','peak_bytes','retired_bytes','phys_footprint_before','phys_footprint_after','library_sha256')},
       live=ck['live'],cases=len(table),rt_standard_cases=len(tests),restored_rows=recovered,receipt=pins[ident]))
 for i,(folder,name) in enumerate(SHOTS,1):
  f=d/folder/name
  require(name.startswith(f'{i:02}-') and struct.unpack('>II',f.read_bytes()[16:24])==(2853,2007),'size/order')
 slope=D/'jobs/01/R3/I1/slope.py'
 dump=subprocess.check_output([sys.executable,'-B',slope,d/'quick1/data',d/'full1/data'])
 require(dump==(D/'reviews/measure/meter221/slope.json').read_bytes(),'drift analysis')
 return d,report,pins,dump
def publish(path):
 d,report,pins,dump=evaluate()
 path.mkdir()
 for folder,name in SHOTS:shutil.copyfile(d/folder/name,path/name)
 for ident,_ in CASES:
  src=d/ident
  for n in ('complete.json','run.json','before.json','after.json','launch.log','park.json','result.json','data','recovered'):
   inpath=src/n
   if not inpath.exists(): continue
   dest=path/ident/n;dest.parent.mkdir(exist_ok=True)
   if inpath.is_dir():shutil.copytree(inpath,dest)
   else:shutil.copyfile(inpath,dest)
  for n,h in load(src/'complete.json')['hashes'].items():
   rel=n if n.endswith('.png') else ident+'/'+n
   require(sha(path/rel)==h,'copy error '+rel)
 output(path/'samples.csv',report)
 (path/'slope.json').write_bytes(dump)
 put(path/'verified.json',dict(at=now(),directory=str(d),host=sha(Path(__file__)),proof=pins,images=SHOTS,files=tree(path)))
 print('OK',[(v['mode'],v['valid'],v['errors'],v['restored_rows'])for v in report])
if __name__=='__main__':
 if sys.argv[1:]==['--deliver']:publish(R/'meter/Build221')
 else:print(len(evaluate()[1]),'modes')
