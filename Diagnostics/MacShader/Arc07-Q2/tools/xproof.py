"""Corroborate store/resolver identities for every submission in a finished X run.
The two disjoint F hashes are locked. Original comparisons are not cross-program pairs."""
from audit import *
import runpy
pin=json.loads((M/'jobs/X/r2/pins.json').read_text())
def hs(h,p):
 path=h/p
 val=pin['input'].get(p,pin['output'].get('host/'+p))
 assert val and sha(path)==val,(val,path)
 return val
def verify(n):
 data=batch(n,1);out=[]
 assert data
 for d in data:
  env=d['env'];p=d['period'];k=env['SKYARC_XFULL']
  source=Path(d['cwd'])/'graphics/src/apple'
  suffix='_clear_dusk' if p else ''
  base=hs(source,'bench219/F/'+('clear_dusk' if p else 'daylight')+'.metal')
  store=base if k=='F' else hs(source,'pilot231'+suffix+'.metal')
  arm=env['SKYARC_X_RESOLVE'] if k=='D' else ('base' if k=='N' else 'none')
  assert arm in ['base','none','r1','r2']
  wanted='none' if arm=='none' else (store if arm=='base' else hs(source,'xresolve_'+arm+suffix+'.metal'))
  sw=rows(d['root']/'switch.csv')
  for x,y in zip(sw,d['o']):
   assert tuple(x[t] for t in ('role','serial','rep'))==tuple(y[t] for t in ('role','serial','rep'))
   assert int(y['library'])==2+p and y['sha']==base and (x['src'],x['resolve_arm'],x['resolve_sha'])==(store,arm,wanted)
   assert int(y['read_blits'])==int(y['role']=='read')*(3 if env['SKYARC_TAP']=='yes' else 1)
  if d['seq']:
   runpy.run_path(str(M/'jobs/E1/x2/check.py'))['x_run'](d['root'],M/'logs'/(d['name']+'.log'))
  out.append(dict(run=d['name'],variant=k,period=p,F=base,store=store,resolve=arm,digest=wanted,applied=int(sw[-1]['applied']),formal=len(d['formal'])))
 outcsv(A/(n+'-xproof.csv'),out);print(n,len(out),'Mac X evidence ok')
if __name__=='__main__':
 for name in sys.argv[1:]:verify(name)
