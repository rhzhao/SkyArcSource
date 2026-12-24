"""Fold a single candidate from the unmodified frozen clone. Never install."""
from common import *
import importlib.util
from review import roster
import argparse
sys.dont_write_bytecode=True

def job(name, rev='R1'):
 track=next(k for k,vs in roster.items() if name in vs.split())
 return D/'jobs'/track/rev/name
def call(mod,cmd='apply',file='patch.py',**kw):
 p=mod/file
 spec=importlib.util.spec_from_file_location('p'+digest(os.fsencode(p))[:10],p)
 inst=importlib.util.module_from_spec(spec)
 sys.modules[spec.name]=inst
 sys.path.insert(0,str(mod))
 try:
  spec.loader.exec_module(inst)
  return getattr(inst,cmd)(WORK,**kw)
 finally:sys.path.pop(0)
def deploy(args):
 tag=slug(args.tag)
 trace=D/'work'/('mix-'+tag)
 trace.mkdir()
 start=now()
 require(sha(D/'baseline/218.sha256')=='82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6','pin')
 for check,src in [('218',FROZEN),('A1',D/'baseline/A1')]:
  for line in (D/'baseline'/f'{check}.sha256').read_text().splitlines():
   want,name=line.split(None,1)
   require(sha(src/name)==want,'pin '+name)
 p=trace/'before'
 if WORK.is_dir():WORK.rename(p)
 subprocess.run(['cp','-cR',FROZEN,WORK],check=True)
 versions=dict(x.split('=') for x in args.versions)
 sources={}
 def use(name):
  d=job(name,versions.get(name,'R1'))
  sources.setdefault(name,dict(path=str(d),patch=sha(d/'patch.py') if (d/'patch.py').exists() else None))
  return d
 def step(name):
  print('install hook',name,flush=True)
  call(use(name))
 step('I2');step('I1');step('V1');step('C03')
 armdef={'G':('G3','on'),'GS':('G3','split'),'F':('F1','on'),'FS':('F1','split'),'F2':('F2','on'),'GP':('G1','on')}
 bench=WORK/'graphics/src/apple/bench219'
 for arm in args.arms.split(','):
  if arm=='':continue
  name,mode=armdef[arm]
  log=trace/(arm+'.log')
  tool=use(name)/('inplace.py' if args.gi and name=='G3' else 'patch.py')
  sources[name]['effective']=dict(source=tool.name,sha=sha(tool))
  cmd=[sys.executable,'-B',use('M1')/'apply219.py',tool,mode,D/'baseline/A1',bench/arm,'--json',trace/(arm+'.json')]
  if arm=='GP':cmd+=['--allow-ray-kernel','reflectedHit']
  print('generating',arm,flush=True)
  with log.open('xb')as f:ret=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
  if ret.returncode:
   print(log.read_text()[-1600:]);raise ValueError(arm+' library check')
 if 'GP' in args.arms.split(','):
  if args.gi:
   call(use('G1'),g3=True,gi=True)
   for file in ('gi.json','gi_deltas.json'):
    sources['G3'][file]=sha(use('G3')/file)
    require(sha(use('G1')/file)==sources['G3'][file],'inconsistent GI provenance')
  else:step('G1')
 if not args.novo:
  step('V3')
  src=WORK/'graphics/src/apple/v3_core.rs'
  old='assert_eq!(controls(&[1, 2], 0).unwrap(), &[]);'
  if old in src.read_text():
   src.write_text(src.read_text().replace(old,'assert!(controls(&[1, 2], 0).unwrap().is_empty());'))
   (trace/'v3-test-only.txt').write_text('serde_json PartialEq makes empty array ambiguous, use is_empty. E0283 smoke2.')
 
 if args.motion:
  sources['I2']['motion']=sha(use('I2')/'motion_patch.py')
  call(use('I2'),file='motion_patch.py')
 if args.map:
  require('GP' not in args.arms.split(',') and args.novo,'isolated map only')
  call(use('I2'),file='map_patch.py')
 subprocess.run([sys.executable,'-B',K/'version.py',str(args.build)],check=True)
 subprocess.run([sys.executable,'-B',use('C03')/'check.py','src',WORK],check=True,stdout=(trace/'C03-src.json').open('xb'))
 pin=trace/'src.sha256';pin.write_text(manifest(WORK))
 put(trace/'mix.json',dict(start=start,end=now(),tag=tag,manifest=sha(pin),patches=sources,args=vars(args)))
 print('ready',tag,sha(pin))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('tag');p.add_argument('--build',type=int,default=219)
 p.add_argument('--arms',default='G,GS,F,FS,F2,GP');p.add_argument('--novo',action='store_true')
 p.add_argument('--gi',action='store_true')
 p.add_argument('--motion',action='store_true')
 p.add_argument('--map',action='store_true')
 p.add_argument('--versions',nargs='*',default=[])
 deploy(p.parse_args())
