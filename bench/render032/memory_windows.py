"""Whole-route and last five real seconds, retained even when signal is negative."""
from common import *
from statistics import median
from score import tick,HZ
def analyze(path):
 raw=path/'data';m=load(path/'run.json')
 f=rows(raw/'flight.csv');n=rows(raw/'nora.csv')
 require(len(f)==len(n),'trace')
 trace=[(tick(x['t']),int(v['footprint_bytes']),int(x['allocated_bytes']),int(v['charged_bytes']),int(v['uploads']),float(v['vm_age_ms'])) for x,v in zip(f,n) if tick(x['t'])>=0]
 for s in range(21):
  frame=[u for u in trace if u[0]//HZ==s]
  require(frame,'missing second')
  yield dict(build=m['build'],block=path.parent.name,run=m['run'],arm=m['arm'],quality=m['quality'],period=m['period'],second=s,
   n=len(frame),process_median=median(x[1]for x in frame),process_max=max(x[1]for x in frame),process_last=frame[-1][1],
   gpu_median=median(x[2]for x in frame),gpu_max=max(x[2]for x in frame),gpu_last=frame[-1][2],
   charged_bytes=sum(x[3]for x in frame),uploads=sum(x[4]for x in frame),max_readback_age_ms=max(x[5]for x in frame))
def main(tag):
 result=[];summary=[]
 for x in sorted(D.glob('frames/b*/timed/*/*/complete.json')):
  d=x.parent
  if not(d/'metrics.json').exists():continue
  a=list(analyze(d));result.extend(a)
  b=a[-5:];t=a[0]
  z={k:t[k]for k in ('build','block','run','arm','quality','period')}
  z['bytes_uploaded_last5']=sum(v['charged_bytes']for v in b)
  for k in ('process','gpu'):
   data=[v[k+'_median'] for v in b]
   z[k+'_first_s']=t[k+'_median'];z[k+'_max']=max(v[k+'_max'] for v in a);z[k+'_last']=a[-1][k+'_last']
   z[k+'_last5_change']=data[-1]-data[0];z[k+'_last5_positive']=all(r>l for l,r in zip(data,data[1:]))
  summary.append(z)
 dest=D/'rolls'/slug(tag);dest.mkdir()
 output(dest/'seconds.csv',result);output(dest/'traces.csv',summary)
 print('over seconds, traces, of which monotone process, GPU',len(result),len(summary),sum(t['process_last5_positive']for t in summary),sum(t['gpu_last5_positive']for t in summary))
if __name__=='__main__':main(sys.argv[1])
