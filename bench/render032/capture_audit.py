"""Cross-check physical callbacks, completed command buffers and fixed receipts independently."""
from verify_run import *
from score import tick, HZ
from collections import Counter

def check_frames(meta,fs,ns,rs):
 require(len(fs)==len(ns)==len(rs)==690,'broken fixed capture')
 last=last_gpu=0
 lead=0
 for i,(f,n,r) in enumerate(zip(fs,ns,rs),1):
  err=' frame '+str(i)
  require(str(i)==r['serial']==n['serial'] and n['id']==f['id'] and n['t']==f['t'] and abs(float(n['t'])-(i-61)/30)<0.00002,'route'+err)
  require(f['status']=='4' and f['interrupted']=='0' and n['present_seen']=='1','callback or command'+err)
  require(n['aircraft']=='Arc07' and n['gear']=='0.0000' and (i<=60 or abs(float(n['throttle'])-.57)<1e-4),'pose'+err)
  require(n['uploads']==r['uploads'] and n['planar']==r['planar'] and n['charged_bytes']==r['charged'],'stream'+err)
  require(r['arm']==r['actual']==r['requested']==meta['arm'] and r['library_sha256']==meta['library_sha256'] and r['resources']==meta['resources'],'not actual'+err)
  require(f['quality']==str(meta['quality']) and f['period']==str(meta['period']) and f['rt']=='1' and f['fx']==str(int(meta['quality']==1)),'quality'+err)
  t,s,e,seen=map(tick,[n['submit_s'],f['gpu_start_s'],f['gpu_end_s'],f['present_s']])
  require(0<t<=s<e and last_gpu<s,'GPU order'+err)
  last_gpu=s
  if seen==0:
   require(i<=60 and last==0 and n['displayed']=='0','unexpected zero timestamp'+err)
   lead+=1
  else:
   require(seen>=e and seen>last and n['displayed']=='1','present'+err)
   last=seen
 return dict(count=690,preroll_zero=lead,formal_presented=630,final_tick=last)

def audit(d):
 r=load(d/'run.json');dat=d/'data'
 actual=load(dat/'nora219.json')
 require(actual['rows']==690 and not actual['interrupted'] and actual['run']==r['run'],'end JSON')
 text=(d/'launch.log').read_text(errors='replace')
 require(text.count('Duo done rows=690 interrupted=false')==1 and not any(x in text for x in ('V1 receipt unavailable','V1 receipt write failed','Duo photo error','v3 error')),'completion counter')
 fs,ns,rs=[rows(dat/k)for k in ('flight.csv','nora.csv','route218.csv')]
 out=check_frames(r,fs,ns,rs)
 if r['arm'] in ('VS','VO'):
  v=rows(dat/'v1.frames.csv')
  require(len(v)==690 and all(x['valid']=='1' and x['serial']==q['serial'] and x['arm']==r['arm'] and x['merged_hash']==x['a_hash'] and x['compact']=='22' and x['pages']=='23' and all(x[k]==q[k]for k in ('batches','candidates','tris','candidate_tris'))for x,q in zip(v,rs)),'unsealed V1')
 if r['arm']=='VO':
  require((dat/'v3.seal').read_text().strip()=='VO,690,'+r['run'],'tail missing')
  pages=rows(dat/'v3.pages.csv')
  require(len(pages)==690*22 and all(int(x['serial'])==i//22+1 and int(x['page'])==i%22+1 and x['width']=='4'for i,x in enumerate(pages)),'bad witness index stride')
  out['width_bytes']=4
 if r['arm']=='V':
  expected=rows(D/'jobs/05/R3/V1/evidence/cpu-690.csv')
  require(len(expected)==len(rs) and all(all(x[a]==y[b]for a,b in [('serial','serial'),('batches','logical'),('candidates','edge_runs'),('tris','tris'),('candidate_tris','edge_tris')]) for x,y in zip(rs,expected)),'silent V fallback or wrong selection')
 return out

def test(d):
 r=load(d/'run.json')
 f,n,t=[rows(d/'data'/k)for k in ('flight.csv','nora.csv','route218.csv')]
 print(audit(d))
 bad=[(f,'status','5'),(n,'present_seen','0'),(f,'interrupted','1'),(n,'displayed','0'),(f,'present_s','0'),(n,'serial','689'),(t,'actual','dummy'),(t,'resources','0')]
 for group,key,value in bad:
  old=group[-1][key];group[-1][key]=value
  try:check_frames(r,f,n,t)
  except RuntimeError:pass
  else:raise RuntimeError('accepted bad '+key)
  group[-1][key]=old
 print(len(bad),'tail failures refused')

if __name__=='__main__':test(Path(sys.argv[1]))
