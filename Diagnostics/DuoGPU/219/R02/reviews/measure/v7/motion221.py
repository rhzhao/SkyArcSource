"""Matched 30-frame motion replay against the designated control; no approximate matching."""
from shotgate import *
from quality import rgb,peak
import numpy as np
def pairs(q,original,copy):
 p0,p1=q.group(original,'A'),q.group(copy)
 results=[]
 require(len(p0)==len(p1)==2 and {v['period']for v in p0}=={0,1}=={v['period']for v in p1},'period count')
 for period in (0,1):
  a,b=[next((q.frame/name).glob(f'*-d{period}q1')) for name in (original,copy)]
  metas=[load(d/'run.json')for d in (a,b)]
  require(all(metas[0][k]==metas[1][k]for k in ('quality','period','motion','lock','model','weather','resources','build')),'different capture key')
  motion=[load(d/'motion-verdict.json')for d in (a,b)]
  require(len(motion[0]['frames'])==len(motion[1]['frames'])==30,'motion count')
  fn=[rows(d/'data/flight.csv')for d in (a,b)];nn=[rows(d/'data/nora.csv')for d in (a,b)]
  for x,y in zip(*[v['frames']for v in motion]):
   require(all(x[k]==y[k]for k in ('index','serial','name')) and x['serial']==61+x['index'],'wrong slot')
   i=x['serial']-1
   eq=lambda t,keys:all(t[0][i][k]==t[1][i][k]for k in keys)
   require(eq(fn,'id period t x y z speed mach bank yaw pitch rt fx w h out_w out_h'.split()) and eq(nn,'cx cy cz gear aircraft throttle planar'.split()),'pose')
   paths=[d/'data/Motion'/x['name'] for d in (a,b)]
   require([sha(p)for p in paths]==[x['sha256'],y['sha256']],'motion mutated')
   changed,diff,pos=(0,0,'') if x['sha256']==y['sha256']else peak(np.abs(rgb(paths[0]).astype(np.int16)-rgb(paths[1])))
   results.append(dict(period=period,arm=metas[1]['arm'],index=x['index'],serial=x['serial'],t=fn[0][i]['t'],file=x['name'],changed=changed,peak=diff,where=pos,upload_match=eq(nn,['uploads','charged_bytes']),stream_match=eq(fn,['streaming']),a=x['sha256'],b=y['sha256'],original=str(paths[0]),subject=str(paths[1])))
 return results
if __name__=='__main__':
 g=BatchProof(221)
 s=pairs(g,*sys.argv[1:3])
 output(g.image/(slug(sys.argv[3])+'.csv'),s)
 for p in (0,1):
  v=[z for z in s if z['period']==p]
  print('period',p,'nonidentical',sum(z['a']!=z['b']for z in v),'pixels',sum(z['changed']for z in v),'peak',max(z['peak']for z in v),'upload mismatch',sum(not z['upload_match']for z in v))
