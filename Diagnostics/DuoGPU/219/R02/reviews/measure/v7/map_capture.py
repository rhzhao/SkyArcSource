"""Paired A-only map-entry diagnostics. Diagnostic trajectories are separate from timed Nora."""
from phone import *
import secrets
def sample(b,label,q,cases):
 gate(460)
 with exclusive():
  d=D/'frames'/f'b{b}'/'map'/slug(label);d.mkdir(parents=True)
  pair,p,m=device(b,d/'before.json')
  k=appcode(p,'duo-map-cut.py')
  require(q in (1,2) and cases,'bad map settings')
  put(d/'plan.json',dict(at=now(),build=b,quality=q,label=label,cases=cases,lock=sha(p/'valid.json'),host=sha(Path(__file__)),selector='A',diagnostic=True))
  try:
   for i,(pid,entry) in enumerate(cases,1):
    gate(230)
    require(pid in (0,1) and entry in ('cold','flight'),'bad map exposure')
    meta=dict(run='map-'+secrets.token_hex(8),schema=2,entry=entry,mode=k['ENTRIES'][entry],quality=q,period=pid,build=b,stop='pending')
    dest=d/f'{i:02}-{entry}-d{pid}q{q}'
    dest.mkdir()
    require(pair==confirm(b,dest/'before.json'),'USB changed')
    result=k['collect'](host(),*pair,meta,dest)
    require(pair==confirm(b,dest/'after.json'),'USB receipt')
    require(result==k['offline'](dest,build=b,entry=entry,period=pid,quality=q),'map readback')
    put(dest/'complete.json',dict(at=now(),run=meta['run'],hashes=tree(dest)))
    print(now(),dest.name,result.get('status'),result.get('stop'),str(result.get('errors'))[:200],flush=True)
    require(result['status']!='incomplete' and not result['flight_eligible'],'invalid diagnostic')
  finally:park(b,d)
  put(d/'finished.json',dict(at=now(),groups=[sha(x)for x in sorted(d.glob('*/complete.json'))]))
if __name__=='__main__':
 b,label,q=sys.argv[1:4]
 cases=[(int(s[0]),s[2:])for s in sys.argv[4:]]
 sample(int(b),label,int(q),cases)
