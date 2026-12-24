"""Read-only, per-run pressure at entry and the fixed city windows. Never substitutes for on-screen timing."""
from score import *
from verify_run import receipt,lab
from collections import defaultdict,Counter
from statistics import median
def diagnostics(d):
 meta=load(d/'run.json');b=meta['build'];idx=meta['assignment']
 v=receipt(d,b); L=lab(d,b,meta); score=measured(d)
 require(score['issues']==[] and score['arm']=='A','not a clean control run')
 raw=d/'data'
 x,y,z=[rows(raw/p) for p in ('flight.csv','nora.csv','route218.csv')]
 result=[]
 prev=busy=lastshow=0
 for i,(f,n,r) in enumerate(zip(x,y,z),1):
  require(f['status']=='4' and f['interrupted']=='0' and n['present_seen']=='1','completion')
  start,end,show,submit=[tick(t)for t in (f['gpu_start_s'],f['gpu_end_s'],f['present_s'],n['submit_s'])]
  t=float(f['t'])
  gap=(show-lastshow)/1e5 if lastshow and show else None
  occ=max(0,min(busy,end)-start)
  result.append(dict(serial=i,clock=t,ms=(end-start)/1e5,drawable=float(f['drawable_ms']),encode=float(f['encode_ms']),cpu=float(f['cpu_ms']),wait_gpu=(start-submit)/1e5,
   display_ms=gap,delta_end=(end-prev)/1e5 if prev else None,overlap=occ/1e5,uncovered=max(start-busy,0)/1e5 if busy else None,
   end_to_present=(show-end)/1e5 if show else None,uploads=int(n['uploads']),charged=int(n['charged_bytes']),streaming=int(f['streaming']),
   planar=int(n['planar']),inflight=int(n['in_flight']),power=n['battery_state'],thermal=f['thermal'],memory=int(n['footprint_bytes']),allocated=int(f['allocated_bytes'])))
  prev=end;busy=max(busy,end);lastshow=show
 a=score['summary']['all'];worst={m['serial'] for m in score['worst_rows']}
 windows=dict(preroll=(-2,0),entry=(0,.2),settle=(.2,.5),opening=(0,1),second=(1,2),next=(2,4),port=(6.18,7.18),oldtown=(7.37,9.6),dome=(8.6,9.6),lake=(14.3,15.3),east=(16.3,17.3),roof=(17.8,18.8),out=(19.6,20.6),all=(0,21),worst=None)
 for k,win in windows.items():
  u=[r for r in result if (win[0]<=r['clock']<win[1] if win else r['serial']in worst)]
  if not u:continue
  out=dict(build=b,period=meta['period'],q=meta['quality'],run=meta['run'],group=d.parent.name,slot=idx['at'],window=k,n=len(u),start=u[0]['clock'],end=u[-1]['clock'],first=u[0]['serial'],last=u[-1]['serial'],heat=','.join(map(str,score['heat'])),first_clock=a['start'],worst=a['worst'],upload_frames=sum(m['uploads']>0 for m in u),uploads=sum(m['uploads']for m in u),charged=sum(m['charged']for m in u),stream=sum(m['streaming']for m in u),overlap_n=sum(m['overlap']>0 for m in u),idle_n=sum((m['uncovered'] or 0)>0 for m in u),planar=sum(m['planar']for m in u),three=sum(m['inflight']==3 for m in u))
  for field in ('ms','delta_end','display_ms','drawable','encode','cpu','wait_gpu','end_to_present','uncovered','overlap','memory','allocated'):
   seg=[m[field]for m in u if m[field]is not None];out['med_'+field]=round(median(seg),6) if seg else ''
  yield out
if __name__=='__main__':
 b=int(sys.argv[1]);guide=slug(sys.argv[2]);mode=slug(sys.argv[3])
 root=D/'frames'/f'b{b}'/'timed';dest=D/'rolls'/guide;dest.mkdir()
 plans=[p for p in sorted(root.glob('*/plan.json')) if load(p)['stage']==mode and load(p)['arm']=='A' and (p.parent/'verified.json').exists()]
 records=[r for p in plans for d in sorted(p.parent.glob('*/complete.json'))for r in diagnostics(d.parent)]
 output(dest/'windows.csv',records)
 result=[]
 for p in (0,1):
  for key in dict.fromkeys(z['window']for z in records):
   part=[z for z in records if z['window']==key and z['period']==p]
   if not part:continue
   totals={name:sum(z[name]for z in part)for name in ('n','upload_frames','charged','overlap_n','idle_n','three','planar','stream')}
   fields={name:round(median(vals),5) if (vals:=[z[name]for z in part if z[name]!='']) else '' for name in part[0] if name.startswith('med_')}
   result.append(dict(window=key,period=p,runs=len(part),**totals,**fields))
   if key in ('worst','dome','east'):print(p,key,len(part),totals['n'],totals['upload_frames'],totals['idle_n'],*[fields['med_'+i]for i in ('ms','delta_end','display_ms','drawable','encode','overlap')])
 output(dest/'medians.csv',result)
 put(dest/'verify.json',dict(at=now(),stage=mode,build=b,inputs={str(p.parent.relative_to(D)):sha(p.parent/'block.json')for p in plans},outputs=tree(dest),script=sha(Path(__file__))))
