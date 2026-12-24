"""Quantify how much of the host-specific gain survives matching the forward expression.
Within one process family, always compute the gain against that program's own F.
Both comparisons are exploratory. Even the conservative scale is NOT a confidence interval."""
from pathlib import Path
import collections,csv,statistics as st,sys
M=Path(__file__).resolve().parents[1]
A=M/'analysis'
def read(path):
 with (A/path).open()as f:return list(csv.DictReader(f))
def run(prefix,period):
 seq=prefix=='seq'; suf='-paired.csv' if seq else '-stats.csv';gain='gpu_saved'if seq else 'gain';drift='gpu_drift'if seq else 'bracket_drift'
 data=[read(prefix+file+period+suf)for file in ('x','xi')]
 zones=['all','old','lake','east','tail'] if seq else ['all','old','lake','east','empty','rest']
 out=[]
 for z in zones:
  def group(i,t):
   pp=[r for r in data[i] if r['tag']==t and r['zone']==z]
   if not pp:return []
   if t!='FF':assert len(pp)==2 and [r['direction']for r in pp]==['up','down']
   return pp
  for tag,inline in (('X1','XI'),('X2','XI2')):
   groups=group(0,tag),group(0,'XB'),group(1,inline),group(1,'XI0')
   if not any(groups):continue
   assert all(groups)
   count={int(r['n'])for rr in groups for r in rr};assert len(count)==1
   n=count.pop()
   for dir_idx,dr in enumerate(('up','down')):
    m,b,f,c=[g[dir_idx]for g in groups]
    native=group(0,'FF'); other=group(1,'FF')
    def scale(one,two,ff):
     return max([.1]+[float(y[q])for y in [one,two]+ff for q in (drift,'pair_abs')])
    gatex=scale(m,b,native);gatef=scale(f,c,other)
    a,h,u,v=[float(g[gain])for g in (m,b,f,c)]
    raw=a-u;adj=(a-h)-(u-v)
    tails={}
    for q in ['p95','p99']:
     col=q+'_saved' if seq else 'rep_'+q+'_gain'
     direct,same,inline_gain,copy=[float(g[col])for g in (m,b,f,c)]
     tails[q+'_gap']=round(direct-inline_gain,6)
     tails[q+'_gap_adj']=round((direct-same)-(inline_gain-copy),6)
    out.append(dict(sample=prefix,period=period,tag=tag,forward=inline,zone=z,n=n,direction=dr,x_run=m['run'],base_run=b['run'],xi_run=f['run'],i0_run=c['run'],x_gain=a,xb_gain=h,forward_gain=u,xi0_gain=v,
     gap=round(raw,6),gap_adj=round(adj,6),noise_X=gatex,noise_XI=gatef,noise_sum=round(gatex+gatef,6),both_exceed=int(n>1 and min(raw,adj)>gatex+gatef),both_negative=int(n>1 and max(raw,adj)<-gatex-gatef),**tails))
 return out
if __name__=='__main__':
 for prefix in sys.argv[1:]:
  assert prefix in ('t2','seq')
  R=run(prefix,'0')+run(prefix,'1')
  with (A/(prefix+'-forward-adjusted.csv')).open('w',newline='')as f:
   w=csv.DictWriter(f,fieldnames=list(R[0]));w.writeheader();w.writerows(R)
  for p in ('0','1'):
   for tag in ('X1','X2'):
    filtered=[r for r in R if r['period']==p and r['tag']==tag and r['zone']=='all']
    assert len(filtered)==2
    print(prefix,p,tag,'average gain delta vs forward',round(st.fmean(x['gap']for x in filtered),5),'after controls',round(st.fmean(x['gap_adj']for x in filtered),5),'above noise',all(r['both_exceed']for r in filtered))
