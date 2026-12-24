from metalio import *
import numpy as np
from decimal import Decimal
ns=lambda t:int(Decimal(t)*1000000000)
if __name__=='__main__':
 a=list(proc('metal-application-command-buffer-submissions'))
 b=np.array([int(x['start'])for x in a],dtype=np.int64)
 c=np.array([ns(x['submit_s'])for x in read(S/'data/nora.csv')])
 d={x['cmdbuffer-id']:int(x['timestamp'])for x in xml('metal-command-buffer-completed')}
 e=np.array([ns(x['gpu_end_s']) for x in read(S/'data/flight.csv')])
 f=np.array([d.get(x['cmdbuffer-id'],0)for x in a])
 g=f>0;print(len(b),len(c),sum(g))
 for j in np.argsort([np.median(np.abs(np.diff(c[i:i+len(a)]-b)))for i in range(len(c)-len(a)+1)])[:4]:
  deltas=c[j:j+len(a)]-b
  print(j, np.percentile(deltas,[0,50,100]).astype(int),np.percentile(abs(np.diff(deltas)),[50,95,100]).astype(int),np.percentile(e[j:j+len(a)][g]-f[g],[0,50,100]).astype(int))
 gpu=defaultdict(list)
 for r in proc('metal-gpu-intervals'):
  t=int(r['start']);gpu[r['cmdbuffer-id']].append((t,t+int(r['duration'])))
 print(len(gpu))
 for r in a[:2]+a[-2:]:
  m=r['cmdbuffer-id']; print(m,r['frame-number'],r['start'],min(gpu[m],default='?'),max(gpu[m],default='?'),d.get(m))
 for k,op in [('gpu_start_s',lambda p:min(x[0] for x in p)),('gpu_end_s',lambda p:max(x[1]for x in p))]:
  xs=np.array([ns(x[k])for x in read(S/'data/flight.csv')]);ys=np.array([op(gpu[r['cmdbuffer-id']]) if gpu[r['cmdbuffer-id']]else 0 for r in a])
  z=ys>0
  err=np.array([np.median(np.abs(np.diff(xs[i:i+len(a)][z]-ys[z])))for i in range(len(xs)-len(a)+1)])
  for j in np.argsort(err)[:2]:
   dt=xs[j:j+len(a)][z]-ys[z]
   print(k,j,err[j],np.percentile(dt,[0,5,50,95,100]).astype(int))
