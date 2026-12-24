from common import *
import collections
def verified218():
 pin=load(D/'baseline/prior218.json')
 root=Path(os.environ['U']); flightset={}
 for key in ('testS11','testS13','testD11','testD13','sun011','sun013','dusk011','dusk013','dSta11','sSta11','refT11','refT12','refT13','refT14'):
  p=root/'runs'/key
  meta=load(p/'run.json'); checks=load(p/'complete.json')
  require(meta['build']==218 and meta['arm']=='A' and meta['receipt']==pin['receipt'],key)
  for name,h in checks['hashes'].items():
   require(sha(p/name)==h,key+' '+name)
  flightset[key]={'path':str(p),'seal':sha(p/'complete.json'),'mode':meta['mode'],'period':meta['period'],'size':checks['size']}
  if meta['mode'] in ('photos','nora-photos'):
   to=D/'images'/'A218'/('day' if meta['period']==0 else 'dusk')/key
   to.mkdir(parents=True,exist_ok=True)
   for num in meta['ids']:
    name=('Nora-' if meta['mode']=='nora-photos' else '')+num+'.png'
    if not (to/name).exists():subprocess.run(['cp','-c',p/'data'/(num+'.png'),to/name],check=True)
    require(sha(to/name)==checks['hashes']['data/'+num+'.png'],name)
 put(D/'baseline/past-sets.json',flightset)
 print(len(flightset),'prior historical controls checked (no scoring)')
def freeze_inputs():
 root=D/'baseline'
 live={line.split('  ',1)[1]:line[:64] for line in (root/'218.sha256').read_text().splitlines() if not line[66:].startswith('reports-apple163/')}
 require(not [p for p,h in live.items() if sha(S/p)!=h],'Changed live source')
 source={k:v for k,v in live.items() if k.split('/')[0] in ('graphics','platform','apps','crates','maps','fixtures','vendor','tools','.local','Cargo.toml','Cargo.lock')}
 record=dict(created=now(),source=sha(root/'218.sha256'),generated=sha(root/'A1.sha256'),route=sha(root/'route120.csv'),git=sha(root/'status.txt'),toolchain=sha(root/'toolchain.txt'),files=len(live),source_files=len(source),archive_only=230,guide=sha(root/'handbook.md'))
 hashes={}
 for name in ['graphics/assets/','maps/','graphics/shaders/','crates/','graphics/src/apple/route','graphics/src/world/lighting/']:
  data=''.join(f'{v}  {k}\n' for k,v in sorted(source.items()) if k.startswith(name))
  hashes[name]=dict(count=data.count('\n'),digest=digest(data.encode()))
 put(root/'freeze.json',dict(record,groups=hashes))
 print(record)
if __name__=='__main__':freeze_inputs();verified218()
