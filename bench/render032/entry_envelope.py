"""Compare repeated approach windows without aligning to an attractive frame."""
from common import *
from shotgate import BatchProof,REFERENCES
from quality import rgb,peak,check
from collections import defaultdict
import numpy as np

EVENTS=['enterA1','enterA2','enterA3','enterA4','enterA5']
def fetch(proof,tag,arm,period,begin=0):
 runs=proof.group(tag,arm)
 m,=[r for r in runs if r['period']==period]
 folder,=[p.parent for p in (proof.frame/tag).glob('*/run.json')if load(p)['run']==m['run']]
 frame=folder/'data'
 require(m['mode']=='nora-photos' and m['motion']==f'{begin}-{begin+29}' and m['quality']==1,'wrong input')
 require(not m.get('plane') and m['model']=='Arc07' and not m.get('video'),'unexpected capture')
 hashes=load(folder/'motion-verdict.json')
 truth=load(folder/'complete.json')
 fs,ns,ts=[rows(frame/t)for t in ('flight.csv','nora.csv','route218.csv')]
 require(len(fs)==len(ns)==len(ts)==690 and len(hashes['frames'])==30,'missing rows')
 fn=[]
 for idx,w in enumerate(hashes['frames'],begin):
  seq=idx+61
  img=f'frame-{idx:04}.png'
  path=frame/'Motion'/img
  require(w['index']==idx and w['serial']==seq and w['name']==img and w['sha256']==truth['hashes']['data/Motion/'+img]==sha(path),'wrong pose or missing image')
  f,n,t=fs[seq-1],ns[seq-1],ts[seq-1]
  require(t['serial']==n['serial']==str(seq) and f['weather']=='0' and t['hidden_sea']=='0','index or weather')
  pose=tuple(f[k]for k in 'id period t x y z speed mach bank yaw pitch rt fx w h out_w out_h full_mirror'.split())+tuple(n[k]for k in 'cx cy cz agl gear aircraft throttle planar'.split())
  state=(f['streaming'],n['uploads'],n['charged_bytes'],f['skips'])
  fn.append(dict(index=idx,serial=seq,file=img,t=f['t'],arm=arm,run=m['run'],period=period,source=tag,path=str(path),pose=pose,state=state,sha256=w['sha256']))
 return fn
def span(group,nbase):
 ref=group[:nbase]
 require(all(r['arm']=='A' for r in ref) and len({r['run'] for r in group})==len(group),'confounded references')
 require(len({(r['pose'],r['index'],r['t'],r['file'])for r in group})==1,'different pose')
 unique={r['sha256']:r['path']for r in ref}
 height,width=2007,2853
 varying=len(unique)>1
 extra=len({r['sha256'] for r in group})>len(unique)
 zero=(0,0,'')
 count,high,where=zero
 if varying or extra:
  it=iter(unique.values());low=rgb(next(it)).astype(np.int16);hi=low.copy()
  for src in it:
   val=rgb(src)
   np.minimum(low,val,out=low);np.maximum(hi,val,out=hi)
  count,high,where=peak(hi-low)
 base=ref[0]
 for r in group:
  off=r['sha256']not in unique
  beyond,diff,pos=zero
  if off:
   subject=rgb(r['path']).astype(np.int16)
   beyond,diff,pos=peak(np.maximum(0,np.maximum(low-subject,subject-hi)))
  same=[b for b in ref if b['state']==r['state']]
  yield dict(((k,v)for k,v in r.items() if k not in ('pose','state')),role='reference'if r in ref else ('restore'if r['arm']=='A' else 'test'),
    pose_id=digest(json.dumps(r['pose']).encode()),streaming=r['state'][0],uploads=r['state'][1],charged_bytes=r['state'][2],skips=r['state'][3],
    state_matches=len(same),matching_file_and_state=any(b['sha256']==r['sha256']for b in same),first_same_image=next((b['run']for b in ref if r['sha256']==b['sha256']),''),A_minimum=nbase,A_files=len(unique),A_variable_px=count,A_peak=high,A_at=where,
    beyond_px=beyond,excess=diff,where=pos)
def main(name,tests):
 proof=BatchProof(221)
 tags=EVENTS+[a for a,b in tests]
 require(len(set(tags))==len(tags),'duplicate group')
 out=[]
 for p in (0,1):
  sources=[fetch(proof,t,'A',p)for t in EVENTS]+[fetch(proof,t,b,p)for t,b in tests]
  for group in zip(*sources):
   out+=list(span(group,len(EVENTS)))
 require(len(out)==60*len(tags),'coverage')
 raw=check([proof.frame/n for n in REFERENCES],[proof.frame/n for n in tags],False,5)
 require(len(raw)==50+10*len(tags),'missing still')
 summary=[]
 for p in (0,1):
  for tag in tags:
   rr=[r for r in out if r['source']==tag and r['period']==p]
   st=[s for s in raw if s['run']==rr[0]['run']]
   require(len(st)==5,'Nora photo set')
   result=dict(period=p,tag=tag,role=rr[0]['role'],run=rr[0]['run'],variable_positions=sum(r['A_files']>1 for r in rr),
    above_A=sum(r['beyond_px']>0 for r in rr),outside_pixels=sum(r['beyond_px']for r in rr),excess=max(r['excess']for r in rr),
    matched_image=sum(bool(r['first_same_image'])for r in rr),both=sum(r['matching_file_and_state']for r in rr),stream_matched=sum(r['state_matches']>0 for r in rr),
    still_excess=sum(r['beyond']for r in st))
   summary.append(result)
   if tag==tags[0]or result['role']!='reference':print(result)
 dest=proof.image/slug(name);dest.mkdir()
 for key,data in [('frames',out),('summary',summary),('stills',raw)]:output(dest/(key+'.csv'),data)
 put(dest/'audit.json',dict(at=now(),refs=EVENTS,tests=tests,callbacks=proof.callback_audit,source_sha=sha(Path(__file__)),evidence=proof.audit,outputs=tree(dest)))
if __name__=='__main__':
 tests=[tuple(v.split(':'))for v in sys.argv[2:]]
 main(sys.argv[1],tests)
