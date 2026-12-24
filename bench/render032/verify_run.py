"""Read-only receipt cross-check for on-device recordings, independent of clock/timing gates."""
from common import *
from phone import source_sha
from functools import lru_cache

@lru_cache(None)
def release(b):
 receipt=load(SCOPE/f'build-{b}/receipt.json')
 require(receipt['new']==receipt['build']==b and receipt['verified'] and receipt['bundle']==BUNDLE and receipt['version']==version(b),'installed bundle')
 for key in ('before','after','install','request'):
  require(sha(Path(receipt['installation'])/(key+('.log' if key=='install' else '.json')))==receipt[key],'install chain '+key)
 p=D/'packages'/slug(receipt['tag'])/'proof/valid.json'
 require(sha(p)==receipt['attest'],'package attestation')
 return receipt,load(p)
def same_device(path,b):
 x=load(path)
 require(x['matched'] and x['transport']=='wired' and x['product']=='iPhone19,4' and x['devicePin']==sha(BEFORE),'USB identity')
 require(x['app']==dict(bundleIdentifier=BUNDLE,bundleVersion=str(b),version=version(b)),'wrong installed app')
 return x['product'],x['os'],x['osBuild']
def receipt(path,b,check_all=True):
 v=load(path/'complete.json')
 names=set(v['hashes'])
 require({'before.json','after.json','launch.log'}<=names,'incomplete receipt')
 require(same_device(path/'before.json',b)==same_device(path/'after.json',b),'device change')
 if check_all:
  for k,h in v['hashes'].items():
   f=path/k
   require(f.resolve().is_relative_to(path.resolve()) and not f.is_symlink() and sha(f)==h,'hash mismatch: '+k)
 return v
def lab(path,b,run):
 cert,proof=release(b)
 require(run['lock']==cert['attest'] and run['build']==b and run['weather']==0 and run['model']=='Arc07','config')
 facts=load(path/'data/nora219.json')
 q=run['quality'];p=run['period'];arm=run['arm']
 l=facts['lab'];key='hardware' if q==2 else ('daylight','clear_dusk')[p]
 lib=l['libs'][key]
 selectors=1
 if run.get('blind') is True:
  require(arm=='A' and run['mode'] in ('nora-stages','nora-photos'),'selector omission is for isolated A diagnostics only')
  args=['--quality',str(q),'--duo',run['mode'],'--run',run['run'],'--only-period',str(p)]
  if run.get('motion'):
   require(run['mode']=='nora-photos','motion selector outside capture')
   args+=['--motion219',run['motion']]
  require(run['args']==args,'unexpected flags for omitted selector')
  selectors=0
 require(facts['selectors']==selectors and facts['run']==run['run'] and facts['gpu']=='Apple A20 Pro GPU' and facts['model']=='iPhone19,4','ID or hardware')
 require(not facts['interrupted'] and str(b)==facts['build'] and not facts['recovery'] and facts['quality']==q and facts['period']==p,'wrong take')
 require(not l['partial'] and l['requested']==l['actual']==arm and lib['loaded'] and lib['origin']==('A' if arm in ('V','VS','VO') else arm) and not lib['note'],'wrong shader')
 require(lib['sha256']==run['library_sha256']==(source_sha(proof,q,p,arm) if arm!='GP' else run['plane_sha']),'library provenance')
 require(l['resources']==run['resources']==load(SCOPE/'resources.json')['resources'] and all(s in l['rt'] for s in ['rt=true','rt_render=true','active=true','requested=true']),'resources or RT')
 return l
if __name__=='__main__':
 b=220
 a=next((D/'frames/b220/timed/noise1').glob('01-*'))
 print(release(b)[0]['tag'],receipt(a,b)['run'],lab(a,b,load(a/'run.json'))['seal'])
